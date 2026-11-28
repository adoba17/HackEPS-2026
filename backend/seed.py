# Propietari: P2 — seed de la classe 3RB amb 12 alumnes (SPEC §8).
"""Dades de demo deterministes: 12 alumnes, 1 professor i historials.

Cridar `seed_clase('3RB')` des de POST /api/seed. És idempotent: si la classe
ja té intents, no en torna a crear.
"""

from __future__ import annotations

import json

from backend import db

# (alumno, concepto, respuesta, resultado, concepto_erroneo, linea_error, nivel, fallos)
_GRUPOS = [
    ("BUCLE_DE_MAS", {"huecos": {"H1": 4}}, "aguado", "BUCLE_DE_MAS", "b4", 2, [
        ("Marc", 3), ("Júlia", 3), ("Pol", 1), ("Aina", 1),
        ("Biel", 1), ("Carla", 1), ("Dani", 1),
    ]),
    ("BUCLE_DE_MENOS", {"huecos": {"H1": 1}}, "grumos", "BUCLE_DE_MENOS", "b4", 2, [
        ("Emma", 1), ("Nil", 1),
    ]),
    (
        "DENTRO_FUERA_BUCLE",
        # Línia equivocada: §5.3 marca DENTRO_FUERA_BUCLE (no l'arranjament a2).
        {"linea": "b1", "arreglo": "a1"},
        "salado", "DENTRO_FUERA_BUCLE", "b4s", 3,
        [("Sara", 1)],
    ),
]


def _ya_hay_intentos(clase: str) -> bool:
    with db._conexion(escritura=False) as conn:
        fila = conn.execute(
            """
            SELECT COUNT(*) AS n
            FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
            WHERE u.class_code = ?
            """,
            (clase,),
        ).fetchone()
    return fila["n"] > 0


def seed_clase(class_code: str = "3RB") -> dict:
    """Crea el seed de la Secció 8. Retorna recompte d'elements creats."""
    clase = db.normalizar_class_code(class_code)
    db.crear_tablas()
    if _ya_hay_intentos(clase):
        return {"ok": True, "creado": False, "alumnos": 12, "intentos": 0}

    # v2.1 (Secció 5.8): la classe de demo existeix i està activa. Si ja és d'un
    # professor, se li deixa; si no, és del professor "Professor" del seed.
    existent = db.obtener_clase(clase)
    if existent is None or existent["profesor_id"] is None:
        profesor = db.obtener_o_crear_profesor("Professor")
        db.asegurar_clase(clase, profesor_id=profesor["id"])
        if not profesor["class_code"]:
            db.abrir_clase_profesor(profesor["id"], clase)
    if db.obtener_clase(clase)["estado"] == "preparada":
        db.cambiar_estado_clase(clase, "activa")
    creados = 0

    for _grupo, respuesta, resultado, concepto, linea, nivel, alumnos in _GRUPOS:
        respuesta_json = json.dumps(respuesta, ensure_ascii=False)
        for nombre, fallos in alumnos:
            usuario = db.obtener_o_crear_usuario(nombre, "alumno", clase)
            for _ in range(fallos):
                db.guardar_intento(
                    alumno_id=usuario["id"],
                    receta_id="crepes_n3" if nivel == 3 else "crepes_n2",
                    nivel=nivel,
                    respuesta_json=respuesta_json,
                    correcto=False,
                    resultado=resultado,
                    concepto_erroneo=concepto,
                    linea_error=linea,
                    pistas_usadas=0,
                    segundos=20,
                )
                creados += 1

    # Laia i Pau: dos encerts seguits, sense pistes (§5.6 avanzados).
    for nombre in ("Laia", "Pau"):
        usuario = db.obtener_o_crear_usuario(nombre, "alumno", clase)
        for receta_id, nivel in (("crepes_n1", 1), ("crepes_n2", 2)):
            db.guardar_intento(
                alumno_id=usuario["id"],
                receta_id=receta_id,
                nivel=nivel,
                respuesta_json=json.dumps({"huecos": {"H1": 3}} if nivel == 2 else {"orden": [
                    "b1", "b2", "b3", "b4", "b5", "b6"
                ]}),
                correcto=True,
                resultado="perfecto",
                concepto_erroneo=None,
                linea_error=None,
                pistas_usadas=0,
                segundos=15,
            )
            creados += 1

    _comptes_demo(clase)
    return {"ok": True, "creado": True, "alumnos": 12, "intentos": creados}


def _comptes_demo(clase: str) -> None:
    """v2.1: comptes de demostració (contrasenya «cuina») per als usuaris del seed."""
    from backend import cuentas

    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            "SELECT id, nombre, rol FROM usuarios WHERE class_code = ?", (clase,)
        ).fetchall()
    for fila in filas:
        usuario = cuentas._slug(fila["nombre"])
        cuentas.asegurar_cuenta_demo(usuario, fila["nombre"], fila["rol"], fila["id"])
