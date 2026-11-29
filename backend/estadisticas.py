# Propietari: P2 — consultes SQL agregades (SPEC §5.6).
"""Consultes per al dashboard (P4) i memòria per alumne (pistes, §6.A).

La IA només interpreta aquestes dades: els números els compta SQL/Python.
"""

from __future__ import annotations

import json

from backend import db
from backend.ai import cargar_catalogo


def _clase(class_code: str) -> str:
    return db.normalizar_class_code(class_code)


def resumen_platos(class_code: str) -> dict[str, int]:
    """Intents d'avui agrupats per resultat (Secció 5.6)."""
    resumen = {resultado: 0 for resultado in db.RESULTADOS}
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT i.resultado AS resultado, COUNT(*) AS n
            FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
            WHERE u.class_code = ? AND date(i.creado_en) = date('now')
            GROUP BY i.resultado
            """,
            (_clase(class_code),),
        ).fetchall()
    for fila in filas:
        resumen[fila["resultado"]] = fila["n"]
    return resumen


def predicciones_clase(class_code: str) -> dict:
    """v2.3: intents d'avui amb predicció i quants l'han encertada (predicció == resultat)."""
    with db._conexion(escritura=False) as conn:
        fila = conn.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(i.prediccion = i.resultado), 0) AS encerts
            FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
            WHERE u.class_code = ? AND date(i.creado_en) = date('now')
              AND i.prediccion IS NOT NULL
            """,
            (_clase(class_code),),
        ).fetchone()
    total, encerts = int(fila["total"]), int(fila["encerts"])
    return {
        "total": total,
        "encerts": encerts,
        "percentatge": round(encerts * 100 / total) if total else None,
    }


def conceptos_por_alumnos(class_code: str) -> list[dict]:
    """Conceptes erronis agrupats, amb noms humans i màx. 3 exemples."""
    catalogo = cargar_catalogo()
    agrupados: dict[str, dict] = {}
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT u.id AS alumno_id, u.nombre AS nombre, i.receta_id AS receta_id,
                   i.respuesta_json AS respuesta_json, i.resultado AS resultado,
                   i.concepto_erroneo AS concepto
            FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
            WHERE u.class_code = ? AND i.concepto_erroneo IS NOT NULL
            ORDER BY i.id DESC
            """,
            (_clase(class_code),),
        ).fetchall()

    for fila in filas:
        codigo = fila["concepto"]
        grupo = agrupados.setdefault(
            codigo,
            {
                "concepto": codigo,
                "nombre": catalogo.get(codigo, {}).get("nombre", codigo),
                "alumnos": [],
                "_ids": set(),
                "ejemplos": [],
            },
        )
        if fila["alumno_id"] not in grupo["_ids"]:
            grupo["_ids"].add(fila["alumno_id"])
            grupo["alumnos"].append(
                {"id": fila["alumno_id"], "nombre": fila["nombre"]}
            )
        if len(grupo["ejemplos"]) < 3:
            try:
                respuesta = json.loads(fila["respuesta_json"])
            except (TypeError, ValueError):
                respuesta = {}
            grupo["ejemplos"].append(
                {
                    "alumno": fila["nombre"],
                    "receta_id": fila["receta_id"],
                    "respuesta": respuesta,
                    "resultado": fila["resultado"],
                }
            )

    resultados = [
        {k: v for k, v in grupo.items() if k != "_ids"}
        for grupo in agrupados.values()
    ]
    for grupo in resultados:
        grupo["n_alumnos"] = len(grupo["alumnos"])
    return sorted(
        resultados, key=lambda g: (-g["n_alumnos"], g["concepto"])
    )


def atascados(class_code: str) -> list[dict]:
    """Alumnes amb >= 3 fallades seguides (Secció 5.6)."""
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT u.id AS alumno_id, u.nombre AS nombre, i.correcto AS correcto,
                   i.receta_id AS receta_id
            FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
            WHERE u.class_code = ?
            ORDER BY u.id, i.id
            """,
            (_clase(class_code),),
        ).fetchall()

    por_alumno: dict[int, list] = {}
    nombres: dict[int, str] = {}
    for fila in filas:
        por_alumno.setdefault(fila["alumno_id"], []).append(fila)
        nombres[fila["alumno_id"]] = fila["nombre"]

    resultado = []
    for alumno_id, intentos in por_alumno.items():
        seguidos = 0
        for intento in reversed(intentos):
            if intento["correcto"] == 0:
                seguidos += 1
            else:
                break
        if seguidos >= 3:
            resultado.append(
                {
                    "alumno_id": alumno_id,
                    "nombre": nombres[alumno_id],
                    "fallos_seguidos": seguidos,
                    "receta_id": intentos[-1]["receta_id"],
                }
            )
    return sorted(resultado, key=lambda a: (-a["fallos_seguidos"], a["nombre"]))


def avanzados(class_code: str) -> list[dict]:
    """Alumnes amb els dos últims intents correctes i sense pistes."""
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT u.id AS alumno_id, u.nombre AS nombre, i.correcto AS correcto,
                   i.pistas_usadas AS pistas
            FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
            WHERE u.class_code = ?
            ORDER BY u.id, i.id
            """,
            (_clase(class_code),),
        ).fetchall()

    por_alumno: dict[int, list] = {}
    nombres: dict[int, str] = {}
    for fila in filas:
        por_alumno.setdefault(fila["alumno_id"], []).append(fila)
        nombres[fila["alumno_id"]] = fila["nombre"]

    return [
        {"alumno_id": alumno_id, "nombre": nombres[alumno_id]}
        for alumno_id, intentos in sorted(por_alumno.items())
        if len(intentos) >= 2
        and all(f["correcto"] == 1 and f["pistas"] == 0 for f in intentos[-2:])
    ]


def alumnos_tabla(class_code: str) -> list[dict]:
    """Taula d'alumnes: intents, encerts, pistes, concepte més freqüent."""
    with db._conexion(escritura=False) as conn:
        usuarios = conn.execute(
            """
            SELECT id, nombre FROM usuarios
            WHERE class_code = ? AND rol = 'alumno' ORDER BY id
            """,
            (_clase(class_code),),
        ).fetchall()
        intentos = conn.execute(
            """
            SELECT i.alumno_id AS alumno_id, i.concepto_erroneo AS concepto,
                   i.correcto AS correcto, i.pistas_usadas AS pistas,
                   i.creado_en AS creado_en
            FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
            WHERE u.class_code = ? ORDER BY i.id
            """,
            (_clase(class_code),),
        ).fetchall()

    conceptos: dict[int, dict[str, int]] = {}
    datos: dict[int, dict] = {}
    for fila in intentos:
        alumno_id = fila["alumno_id"]
        fila_datos = datos.setdefault(
            alumno_id, {"intentos": 0, "aciertos": 0, "pistas": 0, "ultimo_acceso": None}
        )
        fila_datos["intentos"] += 1
        fila_datos["aciertos"] += int(fila["correcto"])
        fila_datos["pistas"] += fila["pistas"]
        fila_datos["ultimo_acceso"] = fila["creado_en"]
        if fila["concepto"]:
            conta = conceptos.setdefault(alumno_id, {})
            conta[fila["concepto"]] = conta.get(fila["concepto"], 0) + 1

    tabla = []
    for usuario in usuarios:
        fila_datos = datos.get(usuario["id"], {
            "intentos": 0, "aciertos": 0, "pistas": 0, "ultimo_acceso": None
        })
        conta = conceptos.get(usuario["id"], {})
        concepto_top = max(conta, key=lambda c: (conta[c], -list(conta).index(c))) if conta else None
        tabla.append({
            "id": usuario["id"],
            "nombre": usuario["nombre"],
            **fila_datos,
            "concepto_top": concepto_top,
        })
    return tabla


def historial_alumno(alumno_id: int, limite: int = 20) -> list[dict]:
    """Últims intents d'un alumne, del més recent al més antic (§5.6)."""
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT * FROM intentos
            WHERE alumno_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (int(alumno_id), int(limite)),
        ).fetchall()
    return [dict(fila) for fila in filas]
