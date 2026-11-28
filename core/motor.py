# Propietari: P1 — ejecutar(), cargar_recetas(), cargar_catalogo(), obtener_receta() (SPEC §5.3, §5.6).
# També propietari de core/contenido/recetas.json i core/contenido/catalogo.json.
"""Motor de Cuina de Codi: càrrega de contingut, ajudants de vista i simulador."""

from __future__ import annotations

import copy
import json
from pathlib import Path

CONTENIDO = Path(__file__).parent / "contenido"

# Camps que mai poden arribar a una plantilla d'alumne (SPEC §5.7).
_CAMPOS_PRIVADOS = ("reglas", "prohibidas", "pistas_fallback", "explicacion_acierto", "mensajes")


def _leer_json(nombre: str) -> dict:
    with open(CONTENIDO / nombre, encoding="utf-8") as f:
        return json.load(f)


def cargar_recetas() -> dict:
    """Retorna el fitxer recetas.json sencer: {"version", "recetas", "proximos_dias"}."""
    return _leer_json("recetas.json")


def cargar_catalogo() -> dict:
    """Retorna catalogo.json: {codi: {"nombre", "descripcion_profesor", "idea_pizarra", "receta_refuerzo"}}."""
    return _leer_json("catalogo.json")


def obtener_receta(receta_id: str) -> dict:
    """Retorna una còpia de la recepta amb aquest id. KeyError si no existeix."""
    for receta in cargar_recetas()["recetas"]:
        if receta["id"] == receta_id:
            return copy.deepcopy(receta)
    raise KeyError(receta_id)


def receta_publica(receta: dict) -> dict:
    """Còpia de la recepta sense cap dada que reveli la solució (SPEC §5.7)."""
    pub = copy.deepcopy(receta)
    for campo in _CAMPOS_PRIVADOS:
        pub.pop(campo, None)
    if "huecos" in pub:
        pub["huecos"] = {
            h: {"opciones": [{"valor": o["valor"]} for o in datos.get("opciones", [])]}
            for h, datos in pub["huecos"].items()
        }
    if "depurar" in pub:
        pub["depurar"] = {
            "arreglos": [{"id": a["id"], "texto": a["texto"]} for a in pub["depurar"].get("arreglos", [])]
        }
    return pub


def _hueco_de(bloque: dict) -> str | None:
    for valor in bloque.get("args", {}).values():
        if isinstance(valor, str) and valor.startswith("@"):
            return valor[1:]
    return None


def aplanar(programa: list[dict]) -> list[dict]:
    """Programa en línies numerades (profunditat primer) per pintar-lo i traduir bloque_id a línia."""
    lineas: list[dict] = []

    def recorrer(bloques: list[dict], sangria: int) -> None:
        for b in bloques:
            lineas.append({
                "numero": len(lineas) + 1,
                "bloque_id": b["id"],
                "texto": b["texto"],
                "sangria": sangria,
                "hueco": _hueco_de(b),
            })
            recorrer(b.get("hijos", []), sangria + 1)

    recorrer(programa, 0)
    return lineas


def ejecutar(receta: dict, respuesta: dict) -> dict:
    """PROVISIONAL: sortida fixa amb la forma exacta de la SPEC §5.3.

    TODO P1: motor real (simulació pas a pas i regles) per a ordenar, completar i depurar.
    """
    def estado(harina, huevo, leche, vueltas):
        return {"ing": {"harina": harina, "huevo": huevo, "leche": leche, "sal": 0},
                "vueltas": vueltas, "temperatura": 0, "servido": False}

    mensaje = receta.get("mensajes", {}).get("grumos", "Ui! La massa té grums...")
    return {
        "ok": False,
        "resultado": "grumos",
        "concepto_erroneo": "BUCLE_DE_MENOS",
        "linea_error": "b4",
        "mensaje": mensaje,
        "frames": [
            {"i": 0, "bloque_id": "b1", "texto": "Afegir 1 farina", "iteracion": None,
             "estado": estado(1, 0, 0, 0), "olla": "ingredientes"},
            {"i": 1, "bloque_id": "b2", "texto": "Afegir 2 ous", "iteracion": None,
             "estado": estado(1, 2, 0, 0), "olla": "ingredientes"},
            {"i": 2, "bloque_id": "b3", "texto": "Afegir 1 llet", "iteracion": None,
             "estado": estado(1, 2, 1, 0), "olla": "ingredientes"},
            {"i": 3, "bloque_id": "b4a", "texto": "Remenar la massa", "iteracion": 1,
             "estado": estado(1, 2, 1, 1), "olla": "mezclando"},
            {"i": 4, "bloque_id": "b6", "texto": "Servir", "iteracion": None,
             "estado": {**estado(1, 2, 1, 1), "temperatura": 180, "servido": True}, "olla": "grumos"},
        ],
        "explicacion_acierto": None,
    }
