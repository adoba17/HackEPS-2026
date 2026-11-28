# Propietari: P2 — rutes de routes_api (SPEC §5.5, §5.7).
"""Endpoints JSON/SSE i fragment HTML per als intents de l'alumne.

`core.motor` és responsabilitat de P1: les funcions es busquen en cridar
l'endpoint (no a l'import). Si encara no existeixen, es respon 503 amb un
missatge explícit per no inventar codi d'una altra part.
"""

from __future__ import annotations

import json
from pathlib import Path

import core.motor as motor
from backend import ai, bus, db, estadisticas, seed
from backend.routes_auth import usuario_desde_cookies
from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter()

# Progressió de la Secció 3: encertar desbloqueja el nivell següent.
_SIGUIENTE = {"crepes_n1": "crepes_n2", "crepes_n2": "crepes_n3"}


def _funcion_motor(nombre: str):
    funcion = getattr(motor, nombre, None)
    if not callable(funcion):
        raise HTTPException(
            status_code=503,
            detail=f"core.motor.{nombre} encara no està disponible (P1)",
        )
    return funcion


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


def _receta_o_404(receta_id: str) -> dict:
    """P1 llança KeyError si no existeix; l'API ha de respondre 404."""
    obtener_receta = _funcion_motor("obtener_receta")
    try:
        receta = obtener_receta(receta_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Recepta no trobada.") from exc
    if receta is None:
        raise HTTPException(status_code=404, detail="Recepta no trobada.")
    return receta


def _numero_linea(receta: dict, bloque_id: str | None) -> int | None:
    """Tradueix l'id de bloc a número de línia amb l'ajudant de P1 (§5.7)."""
    if not bloque_id:
        return None
    lineas = _funcion_motor("aplanar")(receta["programa"])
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
) -> Response:
    """Simula la recepta, desa l'intent, emet SSE i torna el fragment resultat."""
    alumno = _alumno(request)
    respuesta = _respuesta(respuesta_json)

    receta = _receta_o_404(receta_id)

    try:
        resultado = _funcion_motor("ejecutar")(receta, respuesta)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    intento_id = db.guardar_intento(
        alumno_id=alumno["id"],
        receta_id=receta_id,
        nivel=int(receta.get("nivel", 1)),
        respuesta_json=respuesta_json,
        correcto=bool(resultado.get("ok")),
        resultado=resultado["resultado"],
        concepto_erroneo=resultado.get("concepto_erroneo"),
        linea_error=resultado.get("linea_error"),
        segundos=segundos,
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

    return templates.TemplateResponse(
        request=request,
        name="alumno/fragmentos/resultado.html",
        context={
            "intento_id": intento_id,
            "tipo": receta.get("tipo"),
            "resultado": resultado,
            "linea_error_num": _numero_linea(receta, resultado.get("linea_error")),
            "siguiente_receta_id": (
                _SIGUIENTE.get(receta_id) if resultado.get("ok") else None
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

    receta = _receta_o_404(intento["receta_id"])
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
