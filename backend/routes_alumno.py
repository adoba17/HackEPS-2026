# Propietari: P3 — rutes de routes_alumno (SPEC §5.5).
"""GET /alumno (comandes) i GET /alumno/cocina/{receta_id} (joc d'una recepta).

A les plantilles només hi arriben `receta_publica()` i `aplanar()` (SPEC §5.7):
mai regles, solucions ni textos de pistes.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

import core.motor as motor
from backend import db, estadisticas
from backend.routes_auth import usuario_desde_cookies

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter()

# Progressió de la Secció 3: cada nivell es desbloqueja en encertar l'anterior.
_NIVELES = ("crepes_n1", "crepes_n2", "crepes_n3")
_REQUISITO = {"crepes_n2": "crepes_n1", "crepes_n3": "crepes_n2"}


def _polling() -> bool:
    return os.environ.get("POLLING") == "1"


def _alumno(request: Request) -> dict | None:
    usuario = usuario_desde_cookies(request)
    if usuario is None or usuario["role"] != "alumno":
        return None
    return usuario


def _a_inicio() -> RedirectResponse:
    return RedirectResponse("/", status_code=303)


def _estado_clase(usuario: dict) -> str:
    """Estat de la classe de l'alumne (v2.1). Classes antigues sense fila: 'activa'."""
    clase = db.obtener_clase(usuario["class_code"])
    return clase["estado"] if clase else "activa"


def _espera(request: Request, usuario: dict, estado: str):
    """Sala d'espera (classe preparada) o pantalla de classe acabada."""
    clase = db.obtener_clase(usuario["class_code"]) or {"codigo": usuario["class_code"], "nombre": usuario["class_code"]}
    companys = [a["nombre"] for a in estadisticas.alumnos_tabla(usuario["class_code"])]
    return templates.TemplateResponse(
        request=request,
        name="alumno/espera.html",
        context={"usuario": usuario, "clase": clase, "estado": estado, "companys": companys,
                 "acertadas": len(_acertadas(usuario["id"]) & set(_NIVELES))},
    )


def _acertadas(alumno_id: int) -> set[str]:
    return {
        fila["receta_id"]
        for fila in estadisticas.historial_alumno(alumno_id, limite=10000)
        if fila["correcto"]
    }


def _asignadas(alumno_id: int) -> list[str]:
    return list(dict.fromkeys(a["receta_id"] for a in db.obtener_asignaciones_activas(alumno_id)))


def _estado(receta_id: str, acertadas: set[str]) -> str:
    if receta_id in acertadas:
        return "completada"
    requisito = _REQUISITO.get(receta_id)
    if requisito and requisito not in acertadas:
        return "bloqueada"
    return "disponible"


def _comandas(alumno_id: int) -> list[dict]:
    acertadas = _acertadas(alumno_id)
    comandas = []
    for receta_id in _asignadas(alumno_id):
        try:
            receta = motor.obtener_receta(receta_id)
        except KeyError:
            continue
        comandas.append({
            "receta_id": receta_id, "titulo": receta["titulo"], "nivel": receta["nivel"],
            "tipo": receta["tipo"], "estado": "disponible", "especial": True,
        })
    for receta_id in _NIVELES:
        receta = motor.obtener_receta(receta_id)
        comandas.append({
            "receta_id": receta_id, "titulo": receta["titulo"], "nivel": receta["nivel"],
            "tipo": receta["tipo"], "estado": _estado(receta_id, acertadas), "especial": False,
        })
    return comandas


@router.get("/alumno")
def inicio_alumno(request: Request):
    """Comandes de l'alumne. Amb HX-Request retorna només la llista (#comandas)."""
    usuario = _alumno(request)
    if usuario is None:
        return _a_inicio()
    estado = _estado_clase(usuario)
    if estado != "activa":
        return _espera(request, usuario, estado)
    context = {
        "usuario": usuario,
        "comandas": _comandas(usuario["id"]),
        "proximos_dias": motor.cargar_recetas().get("proximos_dias", []),
        "polling": _polling(),
    }
    nombre = "alumno/_comandas.html" if request.headers.get("hx-request") else "alumno/inicio.html"
    return templates.TemplateResponse(request=request, name=nombre, context=context)


def _accesible(receta_id: str, alumno_id: int) -> bool:
    if receta_id in _NIVELES:
        return _estado(receta_id, _acertadas(alumno_id)) != "bloqueada"
    return receta_id in _asignadas(alumno_id)


@router.get("/alumno/cocina/{receta_id}")
def cocina(receta_id: str, request: Request):
    """Joc d'una recepta. Només s'envien receta_publica() i aplanar()."""
    usuario = _alumno(request)
    if usuario is None:
        return _a_inicio()
    if _estado_clase(usuario) != "activa":
        return RedirectResponse("/alumno", status_code=303)
    try:
        receta = motor.obtener_receta(receta_id)
    except KeyError:
        return RedirectResponse("/alumno", status_code=303)
    if not _accesible(receta_id, usuario["id"]):
        return RedirectResponse("/alumno", status_code=303)

    publica = motor.receta_publica(receta)
    if receta["tipo"] == "ordenar" and receta.get("orden_inicial"):
        # A ordenar, l'ordre del programa és la solució: la plantilla només el
        # rep barrejat (orden_inicial), tant als blocs com a les línies.
        por_id = {b["id"]: b for b in publica["programa"]}
        publica["programa"] = [por_id[i] for i in receta["orden_inicial"] if i in por_id]

    return templates.TemplateResponse(
        request=request,
        name="alumno/cocina.html",
        context={
            "usuario": usuario,
            "receta": publica,
            "lineas": motor.aplanar(publica["programa"]),
            # Mateixa forma que a inicio.html (§5.7), per a la barra de nivells.
            "comandas": _comandas(usuario["id"]),
        },
    )
