# Propietari: P3 (implementat amb autorització del equip) — rutes de l'alumne.
"""GET /alumno i GET /alumno/cocina/{receta_id} (SPEC §5.5 i §5.7).

Només s'envia a la plantilla la versió pública de la recepta, sense regles,
respostes ni pistes (§5.7). El progrés i les assignacions es llegeixen de la BD.
"""

from __future__ import annotations

import os
from pathlib import Path

import core.motor as motor
from backend import db
from backend.routes_auth import usuario_desde_cookies
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent
router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Seqüència de la Secció 3: cadascuna s'obre en encertar l'anterior.
_PROGRESO = ("crepes_n1", "crepes_n2", "crepes_n3")
_REFUERZO = "batuts_2b"

# Etiquetes de la barra d'exercicis (ids reals del contracte §5.2).
_ETIQUETAS = {
    "crepes_n1": ("1.1", "Crepes clàssiques"),
    "crepes_n2": ("1.2", "Crepes amb bucle"),
    "crepes_n3": ("1.3", "Crepes salades?"),
    "batuts_2b": ("1.4", "Batuts de maduixa"),
}


def _alumno(request: Request) -> dict | None:
    usuario = usuario_desde_cookies(request)
    return usuario if usuario is not None and usuario["role"] == "alumno" else None


def _completadas(alumno_id: int) -> set[str]:
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """SELECT DISTINCT receta_id FROM intentos
               WHERE alumno_id = ? AND correcto = 1""",
            (int(alumno_id),),
        ).fetchall()
    return {fila["receta_id"] for fila in filas}


def _asignadas(alumno_id: int) -> set[str]:
    return {
        fila["receta_id"]
        for fila in db.obtener_asignaciones_activas(int(alumno_id))
    }


def _comandas(alumno_id: int) -> list[dict]:
    """Tiquets de l'inici: estat real, amb la comanda especial si escau."""
    recetas = {r["id"]: r for r in motor.cargar_recetas()["recetas"]}
    completadas = _completadas(alumno_id)
    asignadas = _asignadas(alumno_id)
    comandas: list[dict] = []

    for indice, receta_id in enumerate(_PROGRESO):
        receta = recetas.get(receta_id)
        if receta is None:
            continue
        if receta_id in completadas:
            estado = "completada"
        elif indice == 0 or _PROGRESO[indice - 1] in completadas:
            estado = "disponible"
        else:
            estado = "bloqueada"
        comandas.append({
            "receta_id": receta_id,
            "titulo": receta["titulo"],
            "nivel": receta["nivel"],
            "tipo": receta["tipo"],
            "estado": estado,
            "especial": receta_id in asignadas,
        })

    receta = recetas.get(_REFUERZO)
    if receta is not None and _REFUERZO in asignadas:
        comandas.append({
            "receta_id": _REFUERZO,
            "titulo": receta["titulo"],
            "nivel": receta["nivel"],
            "tipo": receta["tipo"],
            "estado": "completada" if _REFUERZO in completadas else "disponible",
            "especial": True,
        })
    return comandas


def _estrellas(comandas: list[dict]) -> dict:
    """★ 0/8: dues estrelles per recepta acabada, dades reals de la BD."""
    return {
        "actual": 2 * sum(1 for c in comandas if c["estado"] == "completada"),
        "total": 8,
    }


def _nav_ejercicios(comandas: list[dict], activa: str | None = None) -> list[dict]:
    """Barra de lliçons amb estat real; les bloquejades no tenen enllaç."""
    navegacion = []
    for c in comandas:
        numero, titulo = _ETIQUETAS.get(c["receta_id"], ("", c["titulo"]))
        navegacion.append({
            "numero": numero,
            "titulo": titulo,
            "receta_id": c["receta_id"],
            "estado": c["estado"],
            "especial": c["especial"],
            "activa": c["receta_id"] == activa,
        })
    return navegacion


def _accesible(alumno_id: int, receta_id: str) -> bool:
    return any(
        c["receta_id"] == receta_id and c["estado"] != "bloqueada"
        for c in _comandas(alumno_id)
    )


@router.get("/alumno")
def inicio_alumno(request: Request) -> Response:
    usuario = _alumno(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    comandas = _comandas(usuario["id"])
    return templates.TemplateResponse(
        request=request,
        name="alumno/inicio.html",
        context={
            "usuario": usuario,
            "polling": os.environ.get("POLLING") == "1",
            "comandas": comandas,
            "estrellas": _estrellas(comandas),
            "nav_ejercicios": _nav_ejercicios(comandas),
            "proximos_dias": motor.cargar_recetas().get("proximos_dias", []),
        },
    )


@router.get("/alumno/cocina/{receta_id}")
def cocina(request: Request, receta_id: str) -> Response:
    usuario = _alumno(request)
    if usuario is None:
        return RedirectResponse("/", status_code=303)
    try:
        receta_completa = motor.obtener_receta(receta_id)
    except KeyError:
        return RedirectResponse("/alumno", status_code=303)
    if not _accesible(usuario["id"], receta_id):
        return RedirectResponse("/alumno", status_code=303)

    lineas = motor.aplanar(receta_completa["programa"])
    if receta_completa.get("tipo") == "ordenar" and receta_completa.get("orden_inicial"):
        por_id = {linea["bloque_id"]: linea for linea in lineas}
        lineas = [
            por_id[bloque_id] for bloque_id in receta_completa["orden_inicial"]
            if bloque_id in por_id
        ]

    comandas = _comandas(usuario["id"])
    return templates.TemplateResponse(
        request=request,
        name="alumno/cocina.html",
        context={
            "usuario": usuario,
            "polling": os.environ.get("POLLING") == "1",
            "receta": motor.receta_publica(receta_completa),
            "lineas": lineas,
            "comandas": comandas,
            "estrellas": _estrellas(comandas),
            "nav_ejercicios": _nav_ejercicios(comandas, activa=receta_id),
        },
    )
