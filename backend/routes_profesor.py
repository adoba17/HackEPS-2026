# Propietari: P4 — rutes de routes_profesor (SPEC §5.5).
"""Dashboard del professor: /profesor, fragments de pestanya, informe i assignacions.

Totes les dades venen de backend/estadisticas.py i backend/ai.py: aquí només es
llegeixen, es validen i es pinten. La IA suggereix; el professor decideix
(Acceptar / Canviar / Descartar, Secció 1, regla 2).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates

import core.motor as motor
from backend import ai, bus, db, estadisticas, seed
from backend.routes_auth import usuario_desde_cookies

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter()

PESTANYES = ("clase", "alumnos", "informe")
NIVELES = ("crepes_n1", "crepes_n2", "crepes_n3")
PLATS = {
    "perfecto": "Perfecte", "grumos": "Amb grums", "aguado": "Aigualit",
    "salado": "Salat", "crudo": "Cru", "incompleto": "Incomplet",
}


# --- Ajudants de vista (filtres Jinja): codis -> text humà en català --------

def _recetas() -> dict[str, dict]:
    return {r["id"]: r for r in motor.cargar_recetas()["recetas"]}


def _nom_concepte(codigo: str | None) -> str:
    if not codigo:
        return "—"
    return ai.cargar_catalogo().get(codigo, {}).get("nombre", codigo)


def _nom_recepta(receta_id: str | None) -> str:
    receta = _recetas().get(receta_id or "")
    if receta is None:
        return receta_id or "—"
    if receta_id == "batuts_2b":
        return f"{receta['titulo']} (reforç)"
    return f"{receta['titulo']} · nivell {receta['nivel']}"


def _texto_bloque(receta: dict, bloque_id: str | None) -> str:
    pila = list(receta.get("programa", []))
    while pila:
        bloque = pila.pop(0)
        if bloque["id"] == bloque_id:
            return bloque["texto"]
        pila.extend(bloque.get("hijos", []))
    return bloque_id or "?"


def _describir_respuesta(receta_id: str, respuesta: dict | None) -> str:
    """Què va fer l'alumne, en paraules (el professor sí que pot veure-ho tot)."""
    receta = _recetas().get(receta_id)
    respuesta = respuesta if isinstance(respuesta, dict) else {}
    if receta is None:
        return "—"
    if "huecos" in respuesta:
        valores = ", ".join(str(v) for v in respuesta["huecos"].values())
        return f"Ha posat «{valores}» al forat del bucle"
    if "orden" in respuesta:
        return "Ordre: " + " → ".join(_texto_bloque(receta, b) for b in respuesta["orden"])
    if "linea" in respuesta:
        arreglos = {a["id"]: a["texto"] for a in receta.get("depurar", {}).get("arreglos", [])}
        return (f"Ha marcat «{_texto_bloque(receta, respuesta.get('linea'))}»"
                f" i ha triat «{arreglos.get(respuesta.get('arreglo'), '—')}»")
    return "—"


templates.env.filters["concepte"] = _nom_concepte
templates.env.filters["recepta"] = _nom_recepta
templates.env.filters["plat"] = lambda r: PLATS.get(r, r or "—")
templates.env.filters["explicacio"] = lambda c: ai.cargar_catalogo().get(c or "", {}).get("descripcion_profesor", "")
templates.env.filters["idea"] = lambda c: ai.cargar_catalogo().get(c or "", {}).get("idea_pizarra", "")
templates.env.globals["describir_respuesta"] = _describir_respuesta


def _desde_json(texto: str | None) -> dict:
    try:
        valor = json.loads(texto or "{}")
    except (TypeError, ValueError):
        return {}
    return valor if isinstance(valor, dict) else {}


templates.env.filters["fromjson"] = _desde_json


def _hora_local(creado_en: str | None) -> str:
    """SQLite desa CURRENT_TIMESTAMP en UTC: es mostra en l'hora local del servidor."""
    if not creado_en:
        return "—"
    try:
        utc = datetime.fromisoformat(creado_en).replace(tzinfo=timezone.utc)
    except ValueError:
        return creado_en
    return utc.astimezone().strftime("%H:%M")


templates.env.filters["hora"] = _hora_local


# --- Accés ------------------------------------------------------------------

def _profesor(request: Request) -> dict | None:
    usuario = usuario_desde_cookies(request)
    if usuario is None or usuario["role"] != "profesor":
        return None
    return usuario


def _clase_oberta(usuario: dict) -> dict | None:
    """La classe que el professor té oberta, només si és seva (Secció 5.8)."""
    if not usuario.get("class_code"):
        return None
    clase = db.obtener_clase(usuario["class_code"])
    if clase is None or clase["profesor_id"] != usuario["id"]:
        return None
    return clase


def _profesor_api(request: Request) -> dict:
    usuario = _profesor(request)
    if usuario is None:
        raise HTTPException(status_code=403, detail="Cal entrar com a professor.")
    if _clase_oberta(usuario) is None:
        raise HTTPException(status_code=409, detail="Primer obre una de les teves classes.")
    return usuario


def _clase_propia(usuario: dict, codigo: str) -> dict:
    clase = db.obtener_clase(codigo)
    if clase is None or clase["profesor_id"] != usuario["id"]:
        raise HTTPException(status_code=404, detail="No tens cap classe amb aquest codi.")
    return clase


def _polling() -> bool:
    return os.environ.get("POLLING") == "1"


# --- Dades de cada pestanya ---------------------------------------------------

def _tarjetas(clase: str) -> list[dict]:
    """Targetes de la classe: taula d'alumnes + progrés pels 3 nivells."""
    encallats = {a["alumno_id"] for a in estadisticas.atascados(clase)}
    targetes = []
    for fila in estadisticas.alumnos_tabla(clase):
        historial = estadisticas.historial_alumno(fila["id"], limite=1000)
        fets = {h["receta_id"] for h in historial if h["correcto"]}
        actual = next((r for r in NIVELES if r not in fets), None)
        if fila["id"] in encallats:
            estat = "encallat"
        elif actual is None:
            estat = "acabat"
        elif fila["intentos"] == 0:
            estat = "sense_començar"
        else:
            estat = "en_curs"
        targetes.append({
            **fila,
            "estat": estat,
            "niveles": [{"receta_id": r, "fet": r in fets, "actual": r == actual} for r in NIVELES],
            "ultim_concepte": next((h["concepto_erroneo"] for h in historial if h["concepto_erroneo"]), None),
        })
    return targetes


def _contexto_clase(clase: str) -> dict:
    return {
        "clase": db.obtener_clase(clase),  # v2.1: estat (sala d'espera si és 'preparada')
        "resumen": estadisticas.resumen_platos(clase),
        "conceptos": estadisticas.conceptos_por_alumnos(clase),
        "atascados": estadisticas.atascados(clase),
        # Extres de P4 per a les targetes i els avisos (mateixes fonts de §5.6).
        "avanzados": estadisticas.avanzados(clase),
        "alumnos": _tarjetas(clase),
    }


def _contexto_alumnos(clase: str) -> dict:
    alumnos = estadisticas.alumnos_tabla(clase)
    return {
        "alumnos": alumnos,
        "historiales": {a["id"]: estadisticas.historial_alumno(a["id"]) for a in alumnos},
    }


def _alumnos_clase(clase: str) -> list[dict]:
    return [{"id": a["id"], "nombre": a["nombre"]} for a in estadisticas.alumnos_tabla(clase)]


def _recetas_refuerzo() -> list[dict]:
    return [{"id": rid, "titulo": _nom_recepta(rid)} for rid in _recetas()]


def _generar_informe(clase: str) -> tuple[dict, str]:
    """Crida ai.generar_informe_clase i retorna (informe, origen)."""
    conceptos = estadisticas.conceptos_por_alumnos(clase)
    atascados = estadisticas.atascados(clase)
    avanzados = estadisticas.avanzados(clase)
    recetas = [{"id": r["id"], "titulo": r["titulo"], "nivel": r["nivel"]} for r in _recetas().values()]
    nombres = [a["nombre"] for a in _alumnos_clase(clase)]

    resultado = ai.generar_informe_clase(
        conceptos, atascados, avanzados, recetas,
        class_code=clase, alumnos_clase=nombres,
    )
    # Contracte §6C: si ai.py retorna {"informe", "origen"}, es fa servir tal qual.
    if isinstance(resultado, dict) and "informe" in resultado and "origen" in resultado:
        return resultado["informe"], resultado["origen"]
    # Si retorna l'informe sol, l'origen és "fallback" quan coincideix amb el pla B.
    pla_b = ai._validar_informe(
        ai._fallback_informe(conceptos, atascados, avanzados, recetas), recetas, nombres
    )
    return resultado, ("fallback" if resultado == pla_b else "ia")


def _contexto_informe(clase: str, informe: dict | None, origen: str | None, mensaje_ok: str | None = None) -> dict:
    return {
        "informe": informe,
        "origen": origen,
        "alumnos_clase": _alumnos_clase(clase),
        "recetas_refuerzo": _recetas_refuerzo(),
        "mensaje_ok": mensaje_ok,
    }


# --- Rutes ----------------------------------------------------------------------

@router.get("/profesor")
def dashboard(request: Request):
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    clase = _clase_oberta(usuario)
    if clase is None:
        return RedirectResponse("/profesor/clases", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="profesor/dashboard.html",
        context={"usuario": usuario, "tab": "clase", "polling": _polling(), "clase": clase},
    )


@router.get("/profesor/fragmento/{tab}")
def fragmento(tab: str, request: Request, alumno_id: Annotated[int | None, Query()] = None):
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    if _clase_oberta(usuario) is None:  # HTMX: cal anar a triar classe
        return Response(status_code=204, headers={"HX-Redirect": "/profesor/clases"})
    if tab not in PESTANYES:
        raise HTTPException(status_code=404, detail="Pestanya desconeguda.")
    clase = usuario["class_code"]
    if tab == "clase":
        context = _contexto_clase(clase)
    elif tab == "alumnos":
        context = {**_contexto_alumnos(clase), "obert": alumno_id}
    else:
        context = _contexto_informe(clase, None, None)
    context.update({"pestanya": tab, "polling": _polling()})
    return templates.TemplateResponse(
        request=request, name=f"profesor/fragmentos/panel_{tab}.html", context=context
    )


@router.post("/api/profesor/informe")
def informe(request: Request):
    usuario = _profesor_api(request)
    clase = usuario["class_code"]
    datos, origen = _generar_informe(clase)
    return templates.TemplateResponse(
        request=request,
        name="profesor/fragmentos/panel_informe.html",
        context=_contexto_informe(clase, datos, origen),
    )


@router.post("/api/profesor/asignaciones")
def asignar(
    request: Request,
    receta_id: Annotated[str, Form()],
    origen: Annotated[str, Form()],
    alumno_ids: Annotated[list[int] | None, Form()] = None,
):
    """Desa el reforç per als alumnes marcats i avisa-los per SSE (nueva_asignacion)."""
    usuario = _profesor_api(request)
    clase = usuario["class_code"]
    if origen not in db.ORIGENES_ASIGNACION:
        raise HTTPException(status_code=422, detail="origen ha de ser 'ia_aceptada' o 'profesor'.")
    recetas = _recetas()
    if receta_id not in recetas:
        raise HTTPException(status_code=422, detail="Recepta desconeguda.")

    de_la_clase = {a["id"]: a["nombre"] for a in _alumnos_clase(clase)}
    elegidos = [i for i in dict.fromkeys(alumno_ids or []) if i in de_la_clase]

    asignados = []
    for alumno_id in elegidos:
        ja_la_te = any(a["receta_id"] == receta_id for a in db.obtener_asignaciones_activas(alumno_id))
        if not ja_la_te:
            db.crear_asignacion(alumno_id, receta_id, origen)
        asignados.append(alumno_id)

    if asignados:
        bus.publicar(clase, "nueva_asignacion", {
            "alumno_ids": asignados,
            "receta_id": receta_id,
            "titulo": recetas[receta_id]["titulo"],
        })
        noms = ", ".join(de_la_clase[i] for i in asignados)
        mensaje = (f"Fet! «{_nom_recepta(receta_id)}» apareixerà com a Comanda especial del xef "
                   f"per a {len(asignados)} {'alumne' if len(asignados) == 1 else 'alumnes'}: {noms}.")
    else:
        mensaje = "No s'ha assignat res: no has marcat cap alumne de la classe."

    datos, origen_informe = _generar_informe(clase)  # 60 s en memòria cau a ai.py
    return templates.TemplateResponse(
        request=request,
        name="profesor/fragmentos/panel_informe.html",
        context=_contexto_informe(clase, datos, origen_informe, mensaje),
    )


def _panel_clase(request: Request, clase: str, mensaje: str | None = None):
    context = {**_contexto_clase(clase), "pestanya": "clase", "polling": _polling(), "mensaje": mensaje}
    return templates.TemplateResponse(
        request=request, name="profesor/fragmentos/panel_clase.html", context=context
    )


@router.post("/api/profesor/buidar")
def buidar_clase(request: Request):
    """Comença la classe de zero: esborra intents, pistes i assignacions (els usuaris es queden)."""
    usuario = _profesor_api(request)
    clase = usuario["class_code"]
    esborrat = db.borrar_datos_clase(clase)
    ai._CACHE_INFORME.pop(ai.normalizar(clase), None)  # que l'informe no mostri dades velles
    mensaje = (f"Classe {clase} buidada: {esborrat['intentos']} intents, {esborrat['pistas']} pistes "
               f"i {esborrat['asignaciones']} assignacions esborrades.")
    return _panel_clase(request, clase, mensaje)


@router.post("/api/profesor/demo")
def carregar_demo(request: Request):
    """Opció només per a la demo: carrega els 12 alumnes simulats de la Secció 8 si la classe és buida."""
    usuario = _profesor_api(request)
    clase = usuario["class_code"]
    resultat = seed.seed_clase(clase)
    ai._CACHE_INFORME.pop(ai.normalizar(clase), None)
    mensaje = ("Dades de demostració carregades (12 alumnes)." if resultat.get("creado")
               else "La classe ja té intents: buida-la primer si vols carregar la demostració.")
    return _panel_clase(request, clase, mensaje)


# --- Classes del professor (v2.1, Secció 5.8) ------------------------------------

ACCIONS_ESTAT = {"activa": "clase_iniciada", "cerrada": "clase_cerrada"}


@router.get("/profesor/clases")
def mis_clases(request: Request):
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    oberta = _clase_oberta(usuario)
    return templates.TemplateResponse(
        request=request,
        name="profesor/clases.html",
        context={
            "usuario": usuario,
            "clases": db.clases_de_profesor(usuario["id"]),
            "actual": oberta["codigo"] if oberta else None,
            "error": None,
        },
    )


@router.post("/profesor/clases")
def crear_clase(request: Request, nombre: Annotated[str, Form()] = ""):
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    try:
        clase = db.crear_clase(usuario["id"], nombre)
    except ValueError as exc:
        oberta = _clase_oberta(usuario)
        return templates.TemplateResponse(
            request=request,
            name="profesor/clases.html",
            context={"usuario": usuario, "clases": db.clases_de_profesor(usuario["id"]),
                     "actual": oberta["codigo"] if oberta else None, "error": str(exc)},
            status_code=422,
        )
    db.abrir_clase_profesor(usuario["id"], clase["codigo"])
    return _a_dashboard(clase["codigo"])


@router.post("/profesor/clases/{codigo}/obrir")
def obrir_clase(codigo: str, request: Request):
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    clase = _clase_propia(usuario, codigo)
    db.abrir_clase_profesor(usuario["id"], clase["codigo"])
    return _a_dashboard(clase["codigo"])


@router.post("/profesor/clases/{codigo}/estado")
def estado_clase(codigo: str, request: Request, estado: Annotated[str, Form()]):
    """Iniciar (activa), acabar (cerrada) o reobrir (activa) una classe pròpia."""
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    clase = _clase_propia(usuario, codigo)
    if estado not in ACCIONS_ESTAT:
        raise HTTPException(status_code=422, detail="estado ha de ser 'activa' o 'cerrada'.")
    db.cambiar_estado_clase(clase["codigo"], estado)
    bus.publicar(clase["codigo"], ACCIONS_ESTAT[estado], {"codigo": clase["codigo"]})
    db.abrir_clase_profesor(usuario["id"], clase["codigo"])
    return _a_dashboard(clase["codigo"], request)


def _a_dashboard(codigo: str, request: Request | None = None) -> Response:
    """Redirigeix al dashboard i actualitza la cookie class_code (Secció 5.7).

    Des d'HTMX (botons amb hx-confirm) la redirecció es fa amb HX-Redirect.
    """
    if request is not None and request.headers.get("hx-request"):
        response = Response(status_code=204, headers={"HX-Redirect": "/profesor"})
    else:
        response = RedirectResponse("/profesor", status_code=303)
    response.set_cookie("class_code", codigo)
    return response
