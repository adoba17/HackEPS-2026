# Propietari: P2 — classes adaptades desades a la BD (v2.1, SPEC §5.9).
"""Proposta → revisió del professor → acceptada (es converteix en comandes especials).

Les receptes viuen a clases_adaptadas.datos i s'exposen al motor amb un
proveïdor (core.motor.registrar_proveedor): els ids són 'adapt<id>_<n>'.
El proveïdor treu sempre '_solucion', que només veu el professor.
"""

from __future__ import annotations

import json
import re

import core.motor as motor
from backend import ai_classe, db

_ID = re.compile(r"^adapt(\d+)_(\d+)$")


def _fila(fila) -> dict | None:
    if fila is None:
        return None
    datos = dict(fila)
    datos["datos"] = json.loads(datos["datos"])
    return datos


def obtener(adaptada_id: int) -> dict | None:
    with db._conexion(escritura=False) as conn:
        return _fila(conn.execute("SELECT * FROM clases_adaptadas WHERE id = ?", (int(adaptada_id),)).fetchone())


def de_clase(class_code: str) -> list[dict]:
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            "SELECT * FROM clases_adaptadas WHERE clase_codigo = ? ORDER BY id DESC",
            (db.normalizar_class_code(class_code),),
        ).fetchall()
    return [_fila(f) for f in filas]


def proponer(alumno: dict, class_code: str) -> dict:
    """Genera i desa una proposta (estat 'propuesta') per a l'alumne."""
    with db._conexion() as conn:
        adaptada_id = conn.execute(
            "INSERT INTO clases_adaptadas (alumno_id, clase_codigo, datos, origen) VALUES (?, ?, '{}', 'fallback')",
            (alumno["id"], db.normalizar_class_code(class_code)),
        ).lastrowid
    propuesta, origen = ai_classe.proponer_clase_adaptada(alumno, f"adapt{adaptada_id}")
    with db._conexion() as conn:
        conn.execute(
            "UPDATE clases_adaptadas SET datos = ?, origen = ? WHERE id = ?",
            (json.dumps(propuesta, ensure_ascii=False), origen, adaptada_id),
        )
    return obtener(adaptada_id)


def cambiar_estado(adaptada_id: int, estado: str) -> dict | None:
    with db._conexion() as conn:
        conn.execute("UPDATE clases_adaptadas SET estado = ? WHERE id = ?", (estado, int(adaptada_id)))
    return obtener(adaptada_id)


def receptes_acceptades(alumno_ids: list[int]) -> list[str]:
    """Ids de receptes de classes adaptades acceptades per a aquests usuaris (del mateix compte)."""
    if not alumno_ids:
        return []
    marques = ",".join("?" * len(alumno_ids))
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            f"SELECT datos FROM clases_adaptadas WHERE estado = 'aceptada' AND alumno_id IN ({marques}) ORDER BY id",
            tuple(alumno_ids),
        ).fetchall()
    return [r["id"] for f in filas for r in json.loads(f["datos"]).get("receptes", [])]


def _proveedor(receta_id: str) -> dict | None:
    """Proveïdor per al motor: només receptes d'adaptades no descartades, sense la solució."""
    coincidencia = _ID.match(receta_id or "")
    if coincidencia is None:
        return None
    adaptada = obtener(int(coincidencia.group(1)))
    if adaptada is None or adaptada["estado"] == "descartada":
        return None
    for receta in adaptada["datos"].get("receptes", []):
        if receta.get("id") == receta_id:
            return {k: v for k, v in receta.items() if k != "_solucion"}
    return None


motor.registrar_proveedor(_proveedor)
