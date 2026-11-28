# Propietari: P4 (implementat amb autorització del equip) — dashboard del professor.
"""Rutes del professor i els seus fragments HTMX (SPEC §5.5 i §5.7).

Totes les xifres venen de `estadisticas` (SQL) i la IA només interpreta. El
professor decidirà sempre amb Acceptar / Canviar / Descartar.
"""

from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

import core.motor as motor
from backend import ai, bus, db, estadisticas
from backend.routes_auth import usuario_desde_cookies
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent
router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

_PESTANYES = ("clase", "alumnos", "informe")

# Etiquetes visibles de la barra d'exercicis. Els ids segueixen sent els del
# contracte (§5.2); només es canvia l'etiqueta que veu el professor.
_ETIQUETAS_EJERCICIO = {
    "crepes_n1": "1.1 Crepes clàssiques",
    "crepes_n2": "1.2 Completa el bucle",
    "crepes_n3": "1.3 Crepes salades?",
    "batuts_2b": "Reforç · Batuts de maduixa",
}


def _etiqueta(receta_id: str) -> str:
    return _ETIQUETAS_EJERCICIO.get(receta_id, "Exercici")


def _hora(fila: dict | None) -> str:
    """HH:MM d'un intent real (creado_en de SQLite), sense inventar hores."""
    valor = (fila or {}).get("creado_en") or ""
    return valor[11:16] if len(valor) >= 16 else ""


def _profesor(request: Request) -> dict | None:
    usuario = usuario_desde_cookies(request)
    return usuario if usuario is not None and usuario["role"] == "profesor" else None


def _recetas_disponibles() -> list[dict]:
    return [
        {"id": r["id"], "titulo": r["titulo"]}
        for r in motor.cargar_recetas()["recetas"]
    ]


def _alumnos_clase(class_code: str) -> list[dict]:
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """SELECT id, nombre FROM usuarios
               WHERE class_code = ? AND rol = 'alumno' ORDER BY nombre""",
            (db.normalizar_class_code(class_code),),
        ).fetchall()
    return [{"id": fila["id"], "nombre": fila["nombre"]} for fila in filas]


def _mejoras_clase(clase: str) -> list[dict]:
    """Informe alumne per alumne: què ha de millorar, amb dades de la BD.

    Extension additive del fragment d'informe (§5.7): cap variable del
    contracte es canvia; només s'hi afegeix `informe_alumnos`.
    """
    catalogo = ai.cargar_catalogo()
    mejoras = []
    for alumno in _alumnos_clase(clase):
        historial = estadisticas.historial_alumno(alumno["id"], limite=20)
        fallos = [fila for fila in historial if not fila["correcto"]]
        conceptos = Counter(
            fila["concepto_erroneo"] for fila in fallos
            if fila.get("concepto_erroneo")
        )
        temas = [
            catalogo.get(concepto, {}).get("nombre", concepto)
            for concepto, _ in conceptos.most_common()
        ]
        aciertos = sum(1 for fila in historial if fila["correcto"])
        mejoras.append({
            "id": alumno["id"],
            "nombre": alumno["nombre"],
            "intentos": len(historial),
            "aciertos": aciertos,
            "pistas": sum(fila.get("pistas_usadas", 0) for fila in historial),
            "temas": temas,
            "mejora": temas[0] if temas else "Cap error destacat: pot avançar.",
        })
    return mejoras


def _datos_clase(clase: str, resumen: dict, conceptos: list[dict], atascados: list[dict]) -> dict:
    """Dades derivades per a la vista àmplia del dashboard.

    Extensions de UI (avisos, fitxes, mètriques i desglossament) calculades amb
    les funcions públiques de §5.6. Cap variable del contracte es canvia: només
    s'hi afegeixen claus noves derivades de dades reals.
    """
    catalogo = ai.cargar_catalogo()
    alumnos = estadisticas.alumnos_tabla(clase)
    avanzados = estadisticas.avanzados(clase)
    historiales = {
        a["id"]: estadisticas.historial_alumno(a["id"], limite=20)
        for a in alumnos
    }
    atascados_ids = {a["alumno_id"] for a in atascados}
    avanzados_ids = {a["alumno_id"] for a in avanzados}

    # Quatre mètriques: alumnes treballant, acabats, encallats i % d'encert.
    acabados = sum(
        1 for a in alumnos if a["aciertos"] > 0 and a["id"] not in atascados_ids
    )
    encallados = len(atascados_ids)
    total_alumnos = len(alumnos)
    intentos = sum(resumen.values())
    metricas = {
        "total": total_alumnos,
        "trabajando": max(0, total_alumnos - acabados - encallados),
        "acabados": acabados,
        "encallados": encallados,
        "acierto": round(resumen.get("perfecto", 0) / intentos * 100) if intentos else 0,
    }

    # Fitxes de la quadrícula: estat i concepte amb nom humà del catàleg.
    tiles = []
    for a in alumnos:
        historial = historiales.get(a["id"], [])
        ultimo = historial[0] if historial else None
        if a["id"] in atascados_ids:
            estado = "encallat"
        elif a["aciertos"] > 0:
            estado = "acabat"
        else:
            estado = "en curs"
        concepto = catalogo.get(a["concepto_top"], {}).get("nombre", "—")
        tiles.append({
            "id": a["id"],
            "nombre": a["nombre"],
            "inicial": a["nombre"][:1],
            "estado": estado,
            "ejercicio": _etiqueta(ultimo["receta_id"]) if ultimo else "—",
            "intentos": a["intentos"],
            "pistes": a["pistas"],
            "concepto": concepto,
        })

    # Avisos ordenats per hora real (més recent primer), amb acció ràpida.
    avisos = []
    for a in atascados:
        avisos.append({
            "tipo": "crit",
            "mensaje": f"{a['nombre']} porta {a['fallos_seguidos']} fallades seguides a "
                       f"{_etiqueta(a['receta_id'])}.",
            "hora": _hora((historiales.get(a["alumno_id"]) or [None])[0]),
            "alumno_id": a["alumno_id"],
            "idea": "",
        })
    for grupo in conceptos:
        horas = [
            _hora((historiales.get(alumno["id"]) or [None])[0])
            for alumno in grupo["alumnos"]
        ]
        avisos.append({
            "tipo": "aviso",
            "mensaje": (
                f"{grupo['n_alumnos']} alumne" if grupo["n_alumnos"] == 1
                else f"{grupo['n_alumnos']} alumnes"
            ) + f": {grupo['nombre']}.",
            "hora": max((h for h in horas if h), default=""),
            "alumno_id": None,
            "idea": catalogo.get(grupo["concepto"], {}).get("idea_pizarra", ""),
        })
    for a in avanzados:
        avisos.append({
            "tipo": "ok",
            "mensaje": f"{a['nombre']} acaba sense pistes: pot avançar.",
            "hora": _hora((historiales.get(a["alumno_id"]) or [None])[0]),
            "alumno_id": a["alumno_id"],
            "idea": "",
        })
    avisos.sort(key=lambda av: av["hora"], reverse=True)

    # Desglossament per exercici: intents reals, superats i % d'error.
    por_ejercicio = []
    for receta_id, etiqueta in _ETIQUETAS_EJERCICIO.items():
        filas = [
            h for historial in historiales.values() for h in historial
            if h["receta_id"] == receta_id
        ]
        if not filas:
            continue
        errores = sum(1 for h in filas if not h["correcto"])
        por_ejercicio.append({
            "id": receta_id,
            "nombre": etiqueta,
            "superados": len({h["alumno_id"] for h in filas if h["correcto"]}),
            "intentos": len(filas),
            "error_pct": round(errores / len(filas) * 100),
        })

    return {
        "alumnos": alumnos,
        "historiales": historiales,
        "tiles": tiles,
        "metricas": metricas,
        "avisos": avisos,
        "por_ejercicio": por_ejercicio,
        "avanzados_ids": avanzados_ids,
    }


def _contexto(tab: str, class_code: str, **extra) -> dict:
    """Dades exactes que demana la Secció 5.7 per a cada fragment."""
    context = {
        "tab": tab,
        "catalogo": ai.cargar_catalogo(),
        "polling": os.environ.get("POLLING") == "1",
    }
    if tab == "clase":
        resumen = estadisticas.resumen_platos(class_code)
        conceptos = estadisticas.conceptos_por_alumnos(class_code)
        atascados = estadisticas.atascados(class_code)
        context.update(
            resumen=resumen,
            conceptos=conceptos,
            atascados=atascados,
            **_datos_clase(class_code, resumen, conceptos, atascados),
        )
    elif tab == "alumnos":
        alumnos = estadisticas.alumnos_tabla(class_code)
        context.update(
            alumnos=alumnos,
            historiales={
                a["id"]: estadisticas.historial_alumno(a["id"], limite=8)
                for a in alumnos
            },
        )
    elif tab == "informe":
        context.update(
            informe=None,
            origen="fallback",
            alumnos_clase=_alumnos_clase(class_code),
            recetas_refuerzo=_recetas_disponibles(),
            informe_alumnos=_mejoras_clase(class_code),
            mensaje_ok=None,
        )
    context.update(extra)
    return context


def _fragmento(request: Request, tab: str, context: dict) -> Response:
    return templates.TemplateResponse(
        request=request,
        name=f"profesor/fragmentos/panel_{tab}.html",
        context=context,
    )


def _contenido_informe(request: Request, context: dict) -> Response:
    """El cos de #informe; evita niar un #informe dins d'un altre."""
    return templates.TemplateResponse(
        request=request,
        name="profesor/fragmentos/informe_contenido.html",
        context=context,
    )


def _informe(clase: str) -> tuple[dict, str]:
    """Dades de la Secció 6C; l'origen només etiqueta el fragment."""
    informe = ai.generar_informe_clase(
        estadisticas.conceptos_por_alumnos(clase),
        estadisticas.atascados(clase),
        estadisticas.avanzados(clase),
        _recetas_disponibles(),
        class_code=clase,
        alumnos_clase=[a["nombre"] for a in _alumnos_clase(clase)],
    )
    origen = "ia" if os.environ.get("OPENAI_API_KEY") else "fallback"
    return informe, origen


@router.get("/profesor")
def dashboard(request: Request) -> Response:
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="profesor/dashboard.html",
        context={
            "usuario": usuario,
            "tab": "clase",
            "polling": os.environ.get("POLLING") == "1",
        },
    )


@router.get("/profesor/fragmento/{tab}")
def fragmento(tab: str, request: Request) -> Response:
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    if tab not in _PESTANYES:
        return RedirectResponse("/profesor", status_code=303)
    return _fragmento(
        request, tab, _contexto(tab, usuario["class_code"])
    )


@router.post("/api/profesor/informe")
def generar_informe(request: Request) -> Response:
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    clase = usuario["class_code"]
    informe, origen = _informe(clase)
    return _contenido_informe(
        request,
        _contexto("informe", clase, informe=informe, origen=origen),
    )


@router.post("/api/profesor/llicio")
def controlar_llicio(request: Request, accion: str = Form(...)) -> Response:
    """Botons de control de la lliçó: pausa, represa i final amb informe.

    L'estat es difon a tota la classe amb l'SSE existent (`/api/stream`), sense
    endpoints nous al costat de l'alumne. En acabar, es genera l'informe real
    des de la BD i es torna el panell d'informe per a HTMX.
    """
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    clase = db.normalizar_class_code(usuario["class_code"])

    if accion in ("pausa", "reanudar"):
        estado = "pausada" if accion == "pausa" else "en_curs"
        mensaje = "Lliçó en pausa" if accion == "pausa" else "Lliçó represa"
        bus.publicar(clase, "estado_licion", {"estado": estado, "mensaje": mensaje})
        return Response(
            f'<div class="al al--ok" role="status">{mensaje}</div>',
            media_type="text/html",
        )

    if accion == "acabar":
        informe, origen = _informe(clase)
        bus.publicar(
            clase,
            "estado_licion",
            {
                "estado": "acabada",
                "mensaje": "La lliçó ha acabat. El professor ha penjat l'informe.",
            },
        )
        return _fragmento(
            request,
            "informe",
            _contexto("informe", clase, informe=informe, origen=origen),
        )

    raise HTTPException(status_code=422, detail="Acció de lliçó desconeguda.")


@router.post("/api/profesor/asignaciones")
def asignar(
    request: Request,
    alumno_ids: list[int] = Form(...),
    receta_id: str = Form(...),
    origen: str = Form(...),
) -> Response:
    usuario = _profesor(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    clase = db.normalizar_class_code(usuario["class_code"])

    try:
        receta = motor.obtener_receta(receta_id)
    except KeyError:
        receta = None
    permitidos = {a["id"] for a in _alumnos_clase(clase)}
    seleccionados = [
        alumno_id for alumno_id in dict.fromkeys(alumno_ids)
        if alumno_id in permitidos
    ]
    mensaje = "Cap alumne seleccionat."
    if receta is not None and seleccionados and origen in db.ORIGENES_ASIGNACION:
        for alumno_id in seleccionados:
            db.crear_asignacion(alumno_id, receta_id, origen)
        bus.publicar(
            clase,
            "nueva_asignacion",
            {
                "alumno_ids": seleccionados,
                "receta_id": receta_id,
                "titulo": receta["titulo"],
            },
        )
        nombres = {
            a["id"]: a["nombre"] for a in _alumnos_clase(clase)
        }
        mensaje = (
            f"Reforç «{receta['titulo']}» assignat a "
            + ", ".join(nombres[i] for i in seleccionados)
            + "."
        )

    informe, origen = _informe(clase)
    return _contenido_informe(
        request,
        _contexto(
            "informe", clase,
            informe=informe, origen=origen, mensaje_ok=mensaje,
        ),
    )
