"""Endpoints JSON/SSE i fragment HTML per als intents de l'alumne."""


from __future__ import annotations

import json
from pathlib import Path

import core.motor as motor
from backend import ai, bus, db, estadisticas, seed
from backend.ids_publicos import mapa_ids, originales, visible
from backend.routes_auth import usuario_desde_cookies
from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter()

def _siguiente(receta_id: str) -> str | None:
    """Progressió (Secció 3 i 5.9): el nivell següent dins la mateixa lliçó."""
    return motor.siguiente_receta(receta_id)


def _resum_leccion(receta_id: str) -> dict | None:
    """Resum del concepte de la lliçó (lecciones.json, camp resum), o None."""
    leccion = motor.leccion_de_receta(receta_id)
    return (leccion or {}).get("resum")


def _plato(receta: dict) -> str:
    return motor.plato_de(receta)


def _receta(receta_id: str) -> dict:
    try:
        receta = motor.obtener_receta(receta_id)
    except KeyError:
        receta = None
    if receta is None:
        raise HTTPException(status_code=404, detail="Recepta no trobada.")
    return receta


def _alumno(request: Request) -> dict:
    """L'alumne surt de la cookie user_id; el rol es llegeix de la BD."""
    usuario = usuario_desde_cookies(request)
    if usuario is None or usuario["role"] != "alumno":
        raise HTTPException(status_code=403, detail="Cal entrar com a alumne.")
    return usuario


def _respuesta(respuesta_json: str) -> dict:
    try:
        respuesta = json.loads(respuesta_json)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="respuesta_json no és JSON vàlid.") from exc
    if not isinstance(respuesta, dict):
        raise HTTPException(status_code=422, detail="respuesta_json ha de ser un objecte.")
    return respuesta


def _numero_linea(receta: dict, bloque_id: str | None) -> int | None:
    """Tradueix l'id de bloc a número de línia amb l'ajudant de P1 (§5.7)."""
    if not bloque_id:
        return None
    lineas = motor.aplanar(receta["programa"])
    return next(
        (linea["numero"] for linea in lineas if linea.get("bloque_id") == bloque_id),
        None,
    )


@router.post("/api/intentos")
def crear_intento(
    request: Request,
    receta_id: str = Form(...),
    respuesta_json: str = Form(...),
    segundos: int = Form(...),
    prediccion: str = Form(""),
) -> Response:
    """Simula la recepta, desa l'intent, emet SSE i torna el fragment resultat."""
    alumno = _alumno(request)
    respuesta = _respuesta(respuesta_json)
    prediccion = prediccion.strip() or None  # opcional: buit vol dir que no ha predit
    if prediccion is not None and prediccion not in db.PREDICCIONES:
        raise HTTPException(status_code=422, detail="prediccion no vàlida.")

    receta = _receta(receta_id)
    # El navegador ve ids opacs en l'ordre de visualització (§1): es tradueixen
    # als ids del contingut abans de simular i de desar, perquè el motor, la BD
    # i l'informe del professor continuïn fent servir els ids originals.
    mapa = mapa_ids(receta, alumno["id"])
    respuesta_original = originales(respuesta, mapa)
    receta_visible = visible(receta, mapa)

    try:
        resultado = motor.ejecutar(receta, respuesta_original)
    except ValueError as exc:
        # Algunes validacions del motor enumeren ids canònics en ordre de la
        # solució: el missatge no pot arribar al navegador de l'alumne (§1).
        raise HTTPException(
            status_code=422, detail="La resposta no és vàlida per a aquesta recepta."
        ) from exc

    intento_id = db.guardar_intento(
        alumno_id=alumno["id"],
        receta_id=receta_id,
        nivel=int(receta.get("nivel", 1)),
        respuesta_json=json.dumps(respuesta_original, ensure_ascii=False),
        correcto=bool(resultado.get("ok")),
        resultado=resultado["resultado"],
        concepto_erroneo=resultado.get("concepto_erroneo"),
        linea_error=resultado.get("linea_error"),
        segundos=segundos,
        prediccion=prediccion,
    )

    if resultado.get("ok"):
        db.desactivar_asignacion(alumno["id"], receta_id)

    bus.publicar(
        alumno["class_code"],
        "nuevo_intento",
        {
            "alumno_id": alumno["id"],
            "nombre": alumno["nombre"],
            "receta_id": receta_id,
            "correcto": bool(resultado.get("ok")),
            "resultado": resultado["resultado"],
            "concepto_erroneo": resultado.get("concepto_erroneo"),
        },
    )

    linea_error = resultado.get("linea_error")
    if receta.get("tipo") == "depurar":
        # La línia culpable és la resposta del repte: es desa, però no arriba al navegador.
        linea_error = None
        resultado = {**resultado, "linea_error": None}
    linea_error_num = _numero_linea(receta_visible, visible(linea_error, mapa))
    resultado_visible = visible(resultado, mapa)

    return templates.TemplateResponse(
        request=request,
        name="alumno/fragmentos/resultado.html",
        context={
            "intento_id": intento_id,
            "resultado": resultado_visible,
            "linea_error_num": linea_error_num,
            # Cada recepta dibuixa el seu propi plat (§5.7).
            "plato": _plato(receta),
            "prediccion": prediccion,  # es compara amb el resultat en acabar l'animació
            # El concepte fora de la cuina només s'envia en encertar.
            "resum_leccion": _resum_leccion(receta_id) if resultado.get("ok") else None,
            "siguiente_receta_id": (
                _siguiente(receta_id) if resultado.get("ok") else None
            ),
        },
    )


@router.post("/api/intentos/{intento_id}/pista")
def nueva_pista(intento_id: int, request: Request) -> Response:
    """Pista 1..3 amb memòria de l'alumne; retorna la bombolla de P3."""
    alumno = _alumno(request)
    intento = db.obtener_intento(intento_id)
    if intento is None:
        raise HTTPException(status_code=404, detail="Intent no trobat.")
    if intento["alumno_id"] != alumno["id"]:
        raise HTTPException(status_code=403, detail="Aquest intent no és teu.")

    nivel = db.contar_pistas(intento_id) + 1
    if nivel > 3:
        raise HTTPException(status_code=409, detail="Màxim 3 pistes per intent.")

    receta = _receta(intento["receta_id"])
    try:
        respuesta = json.loads(intento["respuesta_json"])
    except (TypeError, ValueError):
        respuesta = {}

    pistas_previas = [pista["texto"] for pista in db.obtener_pistas(intento_id)]
    historial = [
        {
            "receta_id": fila["receta_id"],
            "resultado": fila["resultado"],
            "concepto_erroneo": fila["concepto_erroneo"],
        }
        for fila in reversed(
            estadisticas.historial_alumno(alumno["id"], limite=5)
        )
    ]
    generada = ai.generar_pista(
        receta,
        respuesta,
        intento["resultado"],
        intento["concepto_erroneo"],
        nivel,
        pistas_previas,
        historial,
    )
    total = db.guardar_pista(
        intento_id, nivel, generada["texto"], generada["origen"]
    )

    return templates.TemplateResponse(
        request=request,
        name="alumno/fragmentos/burbuja_pista.html",
        context={
            "intento_id": intento_id,
            "texto": generada["texto"],
            "nivel_pista": nivel,
            "quedan": max(0, 3 - total),
        },
    )


@router.get("/api/stream")
async def stream(request: Request, class_code: str = Query(...)) -> StreamingResponse:
    """SSE d'una classe. Només s'hi pot escoltar la pròpia classe."""
    usuario = usuario_desde_cookies(request)
    if usuario is None:
        raise HTTPException(status_code=403, detail="Cal iniciar sessió.")
    clase = db.normalizar_class_code(class_code)
    if clase != usuario["class_code"]:
        raise HTTPException(status_code=403, detail="Codi de classe incorrecte.")

    async def eventos():
        yield ": connectat\n\n"
        async for mensaje in bus.suscribir(clase):
            yield mensaje

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/api/seed")
def sembrar(class_code: str = Query("3RB")) -> dict:
    """Crea la classe de demo de la Secció 8 (idempotent)."""
    seed.seed_clase(class_code)
    return {"ok": True}
