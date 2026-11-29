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
from backend import adaptadas, ai, ai_classe, bus, cuentas, db, estadisticas, seed
from backend.routes_auth import cuenta_desde_cookies, usuario_desde_cookies

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter()

PESTANYES = ("clase", "alumnos", "informe", "resum")
PLATS = {
    "perfecto": "Perfecte", "grumos": "Amb grums", "aguado": "Aigualit",
    "salado": "Salat", "crudo": "Cru", "incompleto": "Incomplet", "equivocado": "Equivocat",
}


# --- Ajudants de vista (filtres Jinja): codis -> text humà en català --------

def _recetas() -> dict[str, dict]:
    return {r["id"]: r for r in motor.todas_las_recetas()}  # v2.1: també les de lecciones.json


def _nom_concepte(codigo: str | None) -> str:
    if not codigo:
        return "—"
    return ai.cargar_catalogo().get(codigo, {}).get("nombre", codigo)


def _receta(receta_id: str | None) -> dict | None:
    try:
        return motor.obtener_receta(receta_id or "")
    except KeyError:
        return None


def _nom_recepta(receta_id: str | None) -> str:
    receta = _receta(receta_id)
    if receta is None:
        return receta_id or "—"
    if (receta_id or "").startswith("adapt"):
        return f"{receta['titulo']} · adaptada"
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
    receta = _receta(receta_id)
    respuesta = respuesta if isinstance(respuesta, dict) else {}
    if receta is None:
        return "—"
    if "encaixar" in respuesta:
        piezas = {p["id"]: p["texto"] for p in receta.get("piezas") or []}
        return "Ha arrossegat: " + " → ".join(piezas.get(v, v) for v in respuesta["encaixar"].values())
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
templates.env.globals["aplanar"] = motor.aplanar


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
    niveles = _niveles_clase(clase)
    targetes = []
    for fila in estadisticas.alumnos_tabla(clase):
        historial = estadisticas.historial_alumno(fila["id"], limite=1000)
        fets = {h["receta_id"] for h in historial if h["correcto"]}
        actual = next((r for r in niveles if r not in fets), None)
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
            "niveles": [{"receta_id": r, "fet": r in fets, "actual": r == actual} for r in niveles],
            "ultim_concepte": next((h["concepto_erroneo"] for h in historial if h["concepto_erroneo"]), None),
        })
    return targetes


def _lecciones_clase(clase: str) -> list[dict]:
    lecciones = []
    for leccion_id in db.lecciones_de_clase(clase):
        try:
            lecciones.append(motor.obtener_leccion(leccion_id))
        except KeyError:
            continue
    return lecciones


def _niveles_clase(clase: str) -> list[str]:
    return [r for l in _lecciones_clase(clase) for r in l["recetas"]]


def _contexto_clase(clase: str) -> dict:
    return {
        "clase": db.obtener_clase(clase),  # v2.1: estat (sala d'espera si és 'preparada')
        "resumen": estadisticas.resumen_platos(clase),
        "conceptos": estadisticas.conceptos_por_alumnos(clase),
        "atascados": estadisticas.atascados(clase),
        # Extres de P4 per a les targetes i els avisos (mateixes fonts de §5.6).
        "avanzados": estadisticas.avanzados(clase),
        "alumnos": _tarjetas(clase),
        "predicciones": estadisticas.predicciones_clase(clase),  # v2.3
        "avatares": db.avatares_clase(clase),
    }


def _contexto_alumnos(clase: str) -> dict:
    alumnos = estadisticas.alumnos_tabla(clase)
    return {
        "alumnos": alumnos,
        "historiales": {a["id"]: estadisticas.historial_alumno(a["id"]) for a in alumnos},
        "avatares": db.avatares_clase(clase),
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
        context={"usuario": usuario, "tab": "clase", "polling": _polling(), "clase": clase,
                 "lecciones_clase": db.lecciones_de_clase(clase["codigo"]),
                 "lecciones": motor.cargar_lecciones()["lecciones"],
                 "tutorial": _tutorial(request, "profesor_dashboard")},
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
    elif tab == "resum":
        context = _contexto_resum(clase)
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
            "clases": _clases_amb_lliçons(usuario),
            "actual": oberta["codigo"] if oberta else None,
            "error": None,
            "lecciones": motor.cargar_lecciones()["lecciones"],
            "tutorial": _tutorial(request, "profesor_clases"),
        },
    )


@router.post("/profesor/clases")
def crear_clase(request: Request, nombre: Annotated[str, Form()] = "",
                lecciones: Annotated[list[str] | None, Form()] = None):
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    escollides = _lliçons_valides(lecciones)
    try:
        if lecciones is not None and not escollides:
            raise ValueError("Tria almenys una lliçó per a la classe.")
        clase = db.crear_clase(usuario["id"], nombre)
    except ValueError as exc:
        oberta = _clase_oberta(usuario)
        return templates.TemplateResponse(
            request=request,
            name="profesor/clases.html",
            context={"usuario": usuario, "clases": _clases_amb_lliçons(usuario),
                     "actual": oberta["codigo"] if oberta else None, "error": str(exc),
                     "lecciones": motor.cargar_lecciones()["lecciones"], "tutorial": False},
            status_code=422,
        )
    if escollides:
        db.fijar_lecciones_clase(clase["codigo"], escollides)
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


# --- v2.1 (Secció 5.9): lliçons del dia, comptes, resum i classes adaptades ---------

def _tutorial(request: Request, clau: str) -> bool:
    if request.query_params.get("tutorial") == "1":
        return True
    return cuentas.tutorial_pendiente(cuenta_desde_cookies(request), clau)


def _lliçons_valides(lecciones: list[str] | None) -> list[str]:
    existents = {l["id"] for l in motor.cargar_lecciones()["lecciones"]}
    return [l for l in dict.fromkeys(lecciones or []) if l in existents]


def _clases_amb_lliçons(usuario: dict) -> list[dict]:
    titols = {l["id"]: l for l in motor.cargar_lecciones()["lecciones"]}
    return [{**c, "lecciones": [titols[l] for l in db.lecciones_de_clase(c["codigo"]) if l in titols]}
            for c in db.clases_de_profesor(usuario["id"])]


@router.post("/profesor/clases/{codigo}/lecciones")
def lecciones_clase(codigo: str, request: Request, lecciones: Annotated[list[str] | None, Form()] = None):
    """El professor tria (o canvia) les lliçons del dia. Els alumnes connectats ho veuen al moment."""
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    clase = _clase_propia(usuario, codigo)
    escollides = _lliçons_valides(lecciones)
    if not escollides:
        raise HTTPException(status_code=422, detail="Tria almenys una lliçó.")
    db.fijar_lecciones_clase(clase["codigo"], escollides)
    bus.publicar(clase["codigo"], "lecciones_cambiadas", {"lecciones": escollides})
    return _a_dashboard(clase["codigo"], request)


@router.post("/api/profesor/comptes")
def crear_comptes(request: Request, noms: Annotated[str, Form()] = ""):
    """Crea comptes d'alumne en bloc (un nom per línia), ja units a la classe oberta."""
    usuario = _profesor_api(request)
    nombres = [n.strip() for n in noms.splitlines() if n.strip()][:40]
    try:
        creats = cuentas.crear_cuentas_alumnos(nombres, usuario["class_code"])
    except ValueError as exc:
        creats, error = [], str(exc)
    else:
        error = None if creats else "Escriu almenys un nom (un per línia)."
    return templates.TemplateResponse(
        request=request, name="profesor/fragmentos/comptes.html",
        context={"creats": creats, "error": error, "clase": usuario["class_code"]},
    )


def _resum_guardat(clase: str) -> tuple[dict | None, str | None, str | None]:
    with db._conexion(escritura=False) as conn:
        fila = conn.execute(
            "SELECT datos, origen, creado_en FROM resumenes_clase WHERE clase_codigo = ? ORDER BY id DESC LIMIT 1",
            (clase,),
        ).fetchone()
    if fila is None:
        return None, None, None
    return json.loads(fila["datos"]), fila["origen"], fila["creado_en"]


def _contexto_resum(clase: str, obert: int | None = None) -> dict:
    resum, origen, creado = _resum_guardat(clase)
    titols = {l["id"]: l for l in motor.cargar_lecciones()["lecciones"]}
    return {
        "clase": db.obtener_clase(clase),
        "resum": resum, "origen": origen, "creado_en": creado,
        "lecciones": titols,
        "adaptadas": adaptadas.de_clase(clase),
        "alumnos_clase": {a["id"]: a["nombre"] for a in estadisticas.alumnos_tabla(clase)},
        "encallats": {a["alumno_id"] for a in estadisticas.atascados(clase)},
        "avatares": db.avatares_clase(clase),
        "obert": obert,
    }


def _panel_resum(request: Request, clase: str, obert: int | None = None):
    context = {**_contexto_resum(clase, obert), "pestanya": "resum", "polling": _polling()}
    return templates.TemplateResponse(request=request, name="profesor/fragmentos/panel_resum.html", context=context)


@router.post("/api/profesor/resum")
def generar_resum(request: Request):
    """Resum de final de classe (general i per alumne). IA si n'hi ha; si no, pla B."""
    usuario = _profesor_api(request)
    clase = usuario["class_code"]
    resum, origen = ai_classe.generar_resumen_clase(clase, db.lecciones_de_clase(clase))
    with db._conexion() as conn:
        conn.execute("INSERT INTO resumenes_clase (clase_codigo, datos, origen) VALUES (?, ?, ?)",
                     (clase, json.dumps(resum, ensure_ascii=False), origen))
    return _panel_resum(request, clase)


@router.post("/api/profesor/adaptada")
def proponer_adaptada(request: Request, alumno_id: Annotated[int, Form()]):
    """La IA proposa una classe adaptada per a l'alumne; queda pendent de revisió."""
    usuario = _profesor_api(request)
    clase = usuario["class_code"]
    alumne = {a["id"]: a for a in estadisticas.alumnos_tabla(clase)}.get(alumno_id)
    if alumne is None:
        raise HTTPException(status_code=404, detail="Aquest alumne no és de la classe.")
    propuesta = adaptadas.proponer({"id": alumne["id"], "nombre": alumne["nombre"]}, clase)
    return _panel_resum(request, clase, obert=propuesta["id"])


def _adaptada_propia(usuario: dict, adaptada_id: int) -> dict:
    adaptada = adaptadas.obtener(adaptada_id)
    if adaptada is None or adaptada["clase_codigo"] != usuario["class_code"]:
        raise HTTPException(status_code=404, detail="Proposta no trobada.")
    return adaptada


@router.post("/api/profesor/adaptada/{adaptada_id}/{accio}")
def decidir_adaptada(adaptada_id: int, accio: str, request: Request):
    """El professor decideix: acceptar (l'alumne la rep), descartar o tornar a generar."""
    usuario = _profesor_api(request)
    adaptada = _adaptada_propia(usuario, adaptada_id)
    clase = usuario["class_code"]
    if accio == "acceptar":
        adaptadas.cambiar_estado(adaptada_id, "aceptada")
        receptes = adaptada["datos"].get("receptes", [])
        if receptes:
            bus.publicar(clase, "nueva_asignacion", {
                "alumno_ids": [adaptada["alumno_id"]], "receta_id": receptes[0]["id"],
                "titulo": adaptada["datos"].get("titol", "Classe adaptada"),
            })
        return _panel_resum(request, clase, obert=adaptada_id)
    if accio == "descartar":
        adaptadas.cambiar_estado(adaptada_id, "descartada")
        return _panel_resum(request, clase)
    if accio == "regenerar":
        adaptadas.cambiar_estado(adaptada_id, "descartada")
        nom = {a["id"]: a["nombre"] for a in estadisticas.alumnos_tabla(clase)}.get(adaptada["alumno_id"], "")
        nova = adaptadas.proponer({"id": adaptada["alumno_id"], "nombre": nom}, clase)
        return _panel_resum(request, clase, obert=nova["id"])
    raise HTTPException(status_code=404, detail="Acció desconeguda.")
