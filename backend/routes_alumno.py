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
from backend import adaptadas, cuentas, db, estadisticas
from backend.ids_publicos import mapa_ids, visible
from backend.routes_auth import cuenta_desde_cookies, usuario_desde_cookies

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter()

# Progressió (Secció 3 i 5.9): dins de cada lliçó del dia, cada nivell es
# desbloqueja en encertar l'anterior. Les lliçons les tria el professor per classe.


def _lecciones_clase(class_code: str) -> list[dict]:
    lecciones = []
    for leccion_id in db.lecciones_de_clase(class_code):
        try:
            lecciones.append(motor.obtener_leccion(leccion_id))
        except KeyError:
            continue
    return lecciones


def _niveles(class_code: str) -> list[str]:
    return [r for leccion in _lecciones_clase(class_code) for r in leccion["recetas"]]


def _requisito(receta_id: str) -> str | None:
    leccion = motor.leccion_de_receta(receta_id)
    if leccion is None:
        return None
    i = leccion["recetas"].index(receta_id)
    return leccion["recetas"][i - 1] if i > 0 else None


def _tutorial(request: Request, clau: str) -> bool:
    """Tutorial les primeres vegades (fins que el compte el marca com a vist) o amb ?tutorial=1."""
    if request.query_params.get("tutorial") == "1":
        return True
    return cuentas.tutorial_pendiente(cuenta_desde_cookies(request), clau)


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
    """Estat de la classe de l'alumne. Classes antigues sense fila: 'activa'."""
    clase = db.obtener_clase(usuario["class_code"])
    return clase["estado"] if clase else "activa"


def _espera(request: Request, usuario: dict, estado: str):
    """Sala d'espera (classe preparada) o pantalla de classe acabada."""
    clase = db.obtener_clase(usuario["class_code"]) or {"codigo": usuario["class_code"], "nombre": usuario["class_code"]}
    avatares = db.avatares_clase(usuario["class_code"])
    companys = [{"id": a["id"], "nombre": a["nombre"], "avatar": avatares.get(a["id"])}
                for a in estadisticas.alumnos_tabla(usuario["class_code"])]
    return templates.TemplateResponse(
        request=request,
        name="alumno/espera.html",
        context={"usuario": usuario, "clase": clase, "estado": estado, "companys": companys,
                 "acertadas": len(_acertadas(usuario["id"]) & set(_niveles(usuario["class_code"]))),
                 "total_niveles": len(_niveles(usuario["class_code"]))},
    )


def _acertadas(alumno_id: int) -> set[str]:
    return {
        fila["receta_id"]
        for fila in estadisticas.historial_alumno(alumno_id, limite=10000)
        if fila["correcto"]
    }


def _asignadas(alumno_id: int) -> list[str]:
    """Comandes especials: assignacions actives i classes adaptades acceptades encara no fetes.

    Les adaptades segueixen el compte de l'alumne: si s'accepten en una classe ja
    acabada, l'alumne les troba a la propera classe on entri.
    """
    asignadas = [a["receta_id"] for a in db.obtener_asignaciones_activas(alumno_id)]
    cuenta = cuentas.cuenta_de_usuario(alumno_id)
    files = cuentas.usuarios_de_cuenta(cuenta["id"]) if cuenta else [alumno_id]
    adaptades = adaptadas.receptes_acceptades(files)
    if adaptades:
        fetes = set()
        for fila in files:
            fetes |= _acertadas(fila)
        asignadas += [r for r in adaptades if r not in fetes]
    return list(dict.fromkeys(asignadas))


def _estado(receta_id: str, acertadas: set[str]) -> str:
    if receta_id in acertadas:
        return "completada"
    requisito = _requisito(receta_id)
    if requisito and requisito not in acertadas:
        return "bloqueada"
    return "disponible"


def _comanda(receta_id: str, estado: str, especial: bool) -> dict | None:
    try:
        receta = motor.obtener_receta(receta_id)
    except KeyError:
        return None
    return {"receta_id": receta_id, "titulo": receta["titulo"], "nivel": receta["nivel"],
            "tipo": receta["tipo"], "estado": estado, "especial": especial}


def _lecciones_con_comandas(usuario: dict) -> list[dict]:
    """Lliçons del dia amb les seves comandes (forma de §5.7 + agrupació per lliçó)."""
    acertadas = _acertadas(usuario["id"])
    resultado = []
    for leccion in _lecciones_clase(usuario["class_code"]):
        comandas = [c for c in (_comanda(r, _estado(r, acertadas), False) for r in leccion["recetas"]) if c]
        resultado.append({**leccion, "comandas": comandas})
    return resultado


def _especiales(usuario: dict) -> list[dict]:
    return [c for c in (_comanda(r, "disponible", True) for r in _asignadas(usuario["id"])) if c]


def _comandas(usuario: dict) -> list[dict]:
    """Llista plana de §5.7: primer les especials del xef, després les de les lliçons."""
    return _especiales(usuario) + [c for l in _lecciones_con_comandas(usuario) for c in l["comandas"]]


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
        "comandas": _comandas(usuario),
        "especiales": _especiales(usuario),
        "lecciones": _lecciones_con_comandas(usuario),
        "altres_lecciones": [l for l in motor.cargar_lecciones()["lecciones"]
                             if l["id"] not in db.lecciones_de_clase(usuario["class_code"])],
        "tutorial": _tutorial(request, "alumno_inicio"),
        "polling": _polling(),
    }
    nombre = "alumno/_comandas.html" if request.headers.get("hx-request") else "alumno/inicio.html"
    return templates.TemplateResponse(request=request, name=nombre, context=context)


def _accesible(receta_id: str, usuario: dict) -> bool:
    if receta_id in _asignadas(usuario["id"]):
        return True
    if receta_id in _niveles(usuario["class_code"]):
        return _estado(receta_id, _acertadas(usuario["id"])) != "bloqueada"
    return False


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
    if not _accesible(receta_id, usuario):
        return RedirectResponse("/alumno", status_code=303)

    publica = motor.receta_publica(receta)
    mapa = mapa_ids(receta, usuario["id"])
    if receta["tipo"] == "ordenar" and receta.get("orden_inicial"):
        # A ordenar, l'ordre del programa és la solució: la plantilla només el
        # rep barrejat (orden_inicial), tant als blocs com a les línies.
        por_id = {b["id"]: b for b in publica["programa"]}
        publica["programa"] = [por_id[i] for i in receta["orden_inicial"] if i in por_id]
    if publica.get("piezas"):
        # A encaixar, els blocs per arrossegar es barregen (sempre igual per a cada recepta).
        publica["piezas"] = sorted(publica["piezas"], key=lambda p: mapa[p["id"]])
    if publica.get("depurar", {}).get("arreglos"):
        # A depurar, les opcions tampoc surten en l'ordre del contingut (§1).
        arreglos = publica["depurar"]["arreglos"]
        publica["depurar"]["arreglos"] = sorted(arreglos, key=lambda a: mapa[a["id"]])
    publica = visible(publica, mapa)

    leccion = motor.leccion_de_receta(receta_id)
    if leccion is not None:
        acertadas = _acertadas(usuario["id"])
        barra = [c for c in (_comanda(r, _estado(r, acertadas), False) for r in leccion["recetas"]) if c]
    else:
        barra = []

    return templates.TemplateResponse(
        request=request,
        name="alumno/cocina.html",
        context={
            "usuario": usuario,
            "receta": publica,
            "lineas": motor.aplanar(publica["programa"]),
            # Mateixa forma que a inicio.html (§5.7), per a la barra de nivells:
            # els nivells de la lliçó d'aquesta recepta i les comandes especials.
            "comandas": barra + _especiales(usuario),
            # El resum del concepte només arriba en encertar (resultado.html), mai a la cuina.
            "leccion": {k: v for k, v in leccion.items() if k != "resum"} if leccion else None,
            "tutorial": _tutorial(request, "alumno_cocina"),
        },
    )
