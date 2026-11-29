"""Galeria de comprovació dels dibuixos, només per a desenvolupament (DEBUG=1).

Mostra solucions i errors de totes les receptes: no s'ha d'activar mai amb alumnes.
Els plats surten del motor: es proven totes les respostes possibles de cada recepta.
"""

from __future__ import annotations

import copy
import itertools
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from backend import imagenes
from core import motor

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

PROCES = ("vacia", "ingredientes", "mezclando", "cocinando")
FINALS = ("perfecto", "grumos", "aguado", "salado", "crudo", "incompleto", "equivocado", "cremat")


def _ids(bloques: list[dict], accion: str | None = None) -> list[str]:
    ids: list[str] = []
    for b in bloques or []:
        if accion is None:
            ids.append(b["id"])
        elif b.get("accion") == accion:
            ids.append(b["args"]["hueco"])
        ids += _ids(b.get("hijos"), accion) + _ids(b.get("sino"), accion)
    return ids


def _indice(bloques: list[dict]) -> dict[str, dict]:
    indice: dict[str, dict] = {}
    for b in bloques or []:
        indice[b["id"]] = b
        indice.update(_indice(b.get("hijos")))
        indice.update(_indice(b.get("sino")))
    return indice


def respuestas(receta: dict):
    """Totes les respostes que l'alumne pot enviar a una recepta."""
    tipo = receta["tipo"]
    if tipo == "ordenar":
        for orden in itertools.permutations(b["id"] for b in receta["programa"]):
            yield {"orden": list(orden)}
    elif tipo == "completar":
        noms = list(receta["huecos"])
        opcions = [[o["valor"] for o in receta["huecos"][n]["opciones"]] for n in noms]
        for valors in itertools.product(*opcions):
            yield {"huecos": dict(zip(noms, valors))}
    elif tipo == "encaixar":
        huecos = _ids(receta["programa"], "hueco")
        for peces in itertools.permutations([p["id"] for p in receta["piezas"]], len(huecos)):
            yield {"encaixar": dict(zip(huecos, peces))}
    else:
        for linea, arreglo in itertools.product(_ids(receta["programa"]),
                                                [a["id"] for a in receta["depurar"]["arreglos"]]):
            yield {"linea": linea, "arreglo": arreglo}


def dibujos(receta: dict) -> dict:
    """Passos de procés i plats diferents que la recepta pot arribar a dibuixar."""
    plats_html = templates.env.get_template("alumno/_plats.html").module
    plato = motor.plato_de(receta)
    proces: dict[str, dict | None] = {"vacia": None}
    plats: dict[tuple, dict] = {}
    for respuesta in respuestas(receta):
        try:
            resultado = motor.ejecutar(copy.deepcopy(receta), respuesta)
        except ValueError:
            continue
        for frame in resultado["frames"]:
            if frame["olla"] in PROCES:
                proces.setdefault(frame["olla"], frame["estado"]["ing"])
        if not resultado["frames"]:
            continue
        estado = resultado["frames"][-1]["estado"]
        ing, platos = estado["ing"], estado.get("platos")
        png = str(plats_html.png_plat(plato, ing, platos))
        posats = tuple(sorted(n for n, q in ing.items() if q > 0))
        emplatat = list(platos)[-1].split(":")[-1] if platos else ""
        clau = (png, emplatat, posats)
        plat = plats.setdefault(clau, {"ing": ing, "platos": platos, "png": png.rsplit("/", 1)[-1],
                                       "posats": posats,
                                       "emplatat": emplatat, "estats": set()})
        plat["estats"].add(resultado["resultado"])
    publica = motor.receta_publica(receta)
    if receta["tipo"] == "ordenar" and receta.get("orden_inicial"):
        # La pissarra, amb el mateix ordre barrejat que veu l'alumne.
        por_id = {b["id"]: b for b in publica["programa"]}
        publica["programa"] = [por_id[i] for i in receta["orden_inicial"] if i in por_id]
    return {"id": receta["id"], "titulo": receta.get("titulo", receta["id"]), "plato": plato,
            "receta": publica, "lineas": motor.aplanar(publica["programa"]), "bloques": _indice(publica["programa"]),
            "proces": [(p, proces[p], str(plats_html.png_estri(plato, p, proces[p])).rsplit("/", 1)[-1])
                       for p in PROCES if p in proces],
            "plats": sorted(plats.values(), key=lambda p: (not p["png"], p["posats"]))}


@router.get("/dev/galeria", response_class=HTMLResponse, include_in_schema=False)
def galeria(request: Request):
    if os.environ.get("DEBUG") != "1":
        raise HTTPException(status_code=404)
    receptes = [dibujos(motor.obtener_receta(r["id"])) for r in motor.todas_las_recetas()]
    return templates.TemplateResponse(request=request, name="dev/galeria.html",
                                      context={"receptes": receptes, "finals": FINALS, "usuario": None,
                                               "guixos": sorted(p.stem for p in (imagenes.CARPETA / "pissarra").glob("*.png"))})
