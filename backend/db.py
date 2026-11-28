# Propietari: P2 — Connexió SQLite, creació de taules i operacions bàsiques.
"""Accés a SQLite per a Cuina de Codi (SPEC_UNIFICAT v2, Secció 5.1).

Identificadors en castellà/anglès (Secció 1); docstrings en català.
L'esquema de les 4 taules és exactament el de la Secció 5.1: no s'hi afegeixen
CHECK ni UNIQUE nous. Les validacions es fan a Python.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "cuina.db"

# RLock per si un helper crida un altre helper dins del mateix fil.
_DB_LOCK = threading.RLock()

RESULTADOS = ("perfecto", "grumos", "aguado", "salado", "crudo", "incompleto")
ORIGENES_PISTA = ("ia", "fallback")
ORIGENES_ASIGNACION = ("ia_aceptada", "profesor")


def get_db_path() -> Path:
    """Retorna la ruta de la BD; CUINA_DB_PATH la pot sobreescriure (tests)."""
    env_path = os.environ.get("CUINA_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def get_conn() -> sqlite3.Connection:
    """Obre una connexió amb foreign keys actives i files accessibles per nom."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Cada funció obre/usa/tanca la seva connexió en el mateix fil: no cal
    # check_same_thread=False. El timeout evita errors immediats si un altre
    # procés (tests + uvicorn) té el fitxer bloquejat.
    conn = sqlite3.connect(db_path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")  # SQLite ho desactiva per defecte
    return conn


@contextmanager
def _conexion(escritura: bool = True) -> Iterator[sqlite3.Connection]:
    """Connexió sota el lock global del mòdul.

    Amb escritura=True, BEGIN IMMEDIATE reserva el bloqueig d'escriptura abans
    de qualsevol SELECT (evita el TOCTOU del get-or-create) i fa
    commit/rollback automàtics en sortir.
    """
    with _DB_LOCK:
        conn = get_conn()
        try:
            if escritura:
                conn.execute("BEGIN IMMEDIATE;")
            yield conn
            if escritura:
                conn.commit()
        except BaseException:
            if escritura:
                conn.rollback()
            raise
        finally:
            conn.close()


def crear_tablas() -> None:
    """Crea les 4 taules de la Secció 5.1 si encara no existeixen."""
    sentencias = (
        """
        CREATE TABLE IF NOT EXISTS usuarios (
          id INTEGER PRIMARY KEY,
          nombre TEXT NOT NULL,
          rol TEXT NOT NULL CHECK (rol IN ('alumno','profesor')),
          class_code TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS intentos (
          id INTEGER PRIMARY KEY,
          alumno_id INTEGER NOT NULL REFERENCES usuarios(id),
          receta_id TEXT NOT NULL,
          nivel INTEGER NOT NULL,
          respuesta_json TEXT NOT NULL,        -- tal com s'ha enviat
          correcto INTEGER NOT NULL,           -- 0 o 1
          resultado TEXT NOT NULL,             -- perfecto, grumos, aguado, salado, crudo, incompleto
          concepto_erroneo TEXT,               -- codi del catàleg o NULL
          linea_error TEXT,                    -- id de bloc o NULL
          pistas_usadas INTEGER NOT NULL DEFAULT 0,
          segundos INTEGER,
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS pistas (
          id INTEGER PRIMARY KEY,
          intento_id INTEGER NOT NULL REFERENCES intentos(id),
          nivel INTEGER NOT NULL,
          texto TEXT NOT NULL,
          origen TEXT NOT NULL,                -- 'ia' o 'fallback'
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS asignaciones (
          id INTEGER PRIMARY KEY,
          alumno_id INTEGER NOT NULL REFERENCES usuarios(id),
          receta_id TEXT NOT NULL,
          origen TEXT NOT NULL CHECK (origen IN ('ia_aceptada','profesor')),
          activa INTEGER NOT NULL DEFAULT 1,   -- passa a 0 quan l'alumne encerta
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
    )
    with _conexion() as conn:
        for sql in sentencias:
            conn.execute(sql)


def normalizar_class_code(class_code: str) -> str:
    """Neteja espais i passa el codi de classe a majúscules ('3rb' -> '3RB')."""
    return str(class_code or "").strip().upper()


def obtener_o_crear_usuario(nombre: str, rol: str, class_code: str) -> dict:
    """Busca l'usuari per (nombre, rol, class_code) i el crea si no existeix.

    El nom es compara sense distingir majúscules perquè el seed (Secció 8) desa
    'Marc' i un login pot arribar com a 'marc'; es retorna sempre el nom desat
    a la BD per mantenir coherència amb les estadístiques (Secció 5.6).
    """
    nombre_net = str(nombre or "").strip()
    rol_net = str(rol or "").strip().lower()
    clase_net = normalizar_class_code(class_code)

    if not nombre_net:
        raise ValueError("El nom és obligatori.")
    if rol_net not in ("alumno", "profesor"):
        raise ValueError("El rol ha de ser 'alumno' o 'profesor'.")
    if not clase_net:
        raise ValueError("El codi de classe és obligatori.")

    with _conexion() as conn:
        fila = conn.execute(
            """
            SELECT id, nombre, rol, class_code
            FROM usuarios
            WHERE nombre = ? COLLATE NOCASE AND rol = ? AND class_code = ?
            """,
            (nombre_net, rol_net, clase_net),
        ).fetchone()

        if fila is None:
            cursor = conn.execute(
                """
                INSERT INTO usuarios (nombre, rol, class_code)
                VALUES (?, ?, ?)
                """,
                (nombre_net, rol_net, clase_net),
            )
            vals = (int(cursor.lastrowid), nombre_net, rol_net, clase_net)
        else:
            vals = (fila["id"], fila["nombre"], fila["rol"], fila["class_code"])

    user_id, nombre_db, rol_db, clase_db = vals
    return {
        "id": user_id,
        "nombre": nombre_db,
        "role": rol_db,  # 'rol' a la BD -> 'role' a cookies i plantilles (5.7)
        "class_code": clase_db,
    }


def obtener_usuario_por_id(user_id: int | str) -> dict | None:
    """Recupera un usuari pel seu id (pot venir com a string de cookie)."""
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        return None

    with _conexion(escritura=False) as conn:
        fila = conn.execute(
            "SELECT id, nombre, rol, class_code FROM usuarios WHERE id = ?",
            (uid,),
        ).fetchone()

    if fila is None:
        return None
    return {
        "id": fila["id"],
        "nombre": fila["nombre"],
        "role": fila["rol"],
        "class_code": fila["class_code"],
    }


def guardar_intento(
    alumno_id: int,
    receta_id: str,
    nivel: int,
    respuesta_json: str,
    correcto: bool | int,
    resultado: str,
    concepto_erroneo: str | None = None,
    linea_error: str | None = None,
    pistas_usadas: int = 0,
    segundos: int | None = None,
) -> int:
    """Desa un intent segons 5.1 i retorna el seu id (creado_en és DEFAULT)."""
    if resultado not in RESULTADOS:
        raise ValueError(f"resultado no vàlid: {resultado}")

    with _conexion() as conn:
        cursor = conn.execute(
            """
            INSERT INTO intentos
              (alumno_id, receta_id, nivel, respuesta_json, correcto, resultado,
               concepto_erroneo, linea_error, pistas_usadas, segundos)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                alumno_id,
                receta_id,
                nivel,
                respuesta_json,
                int(bool(correcto)),
                resultado,
                concepto_erroneo,
                linea_error,
                int(pistas_usadas),
                segundos,
            ),
        )
        return int(cursor.lastrowid)


def obtener_intento(intento_id: int) -> dict | None:
    """Retorna un intent complet (inclòs creado_en) o None."""
    with _conexion(escritura=False) as conn:
        fila = conn.execute(
            "SELECT * FROM intentos WHERE id = ?", (intento_id,)
        ).fetchone()
    return dict(fila) if fila is not None else None


def contar_pistas(intento_id: int) -> int:
    """Nombre de pistes desades per a un intent (nivell següent = aquest + 1)."""
    with _conexion(escritura=False) as conn:
        fila = conn.execute(
            "SELECT COUNT(*) AS n FROM pistas WHERE intento_id = ?", (intento_id,)
        ).fetchone()
    return fila["n"]


def obtener_pistas(intento_id: int) -> list[dict]:
    """Pistes ja donades d'un intent, en ordre (per no repetir-les)."""
    with _conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT id, intento_id, nivel, texto, origen, creado_en
            FROM pistas WHERE intento_id = ? ORDER BY id
            """,
            (intento_id,),
        ).fetchall()
    return [dict(fila) for fila in filas]


def guardar_pista(intento_id: int, nivel: int, texto: str, origen: str) -> int:
    """Desa la pista i incrementa pistas_usadas del seu intent.

    Retorna el total de pistes donades (serveix per calcular `quedan`).
    Les validacions d'origen/nivell es fan aquí per no canviar l'esquema 5.1.
    """
    if origen not in ORIGENES_PISTA:
        raise ValueError("origen ha de ser 'ia' o 'fallback'.")
    if nivel not in (1, 2, 3):
        raise ValueError("El nivell de pista ha de ser 1, 2 o 3.")

    with _conexion() as conn:
        conn.execute(
            """
            INSERT INTO pistas (intento_id, nivel, texto, origen)
            VALUES (?, ?, ?, ?)
            """,
            (intento_id, nivel, texto, origen),
        )
        conn.execute(
            "UPDATE intentos SET pistas_usadas = pistas_usadas + 1 WHERE id = ?",
            (intento_id,),
        )
        fila = conn.execute(
            "SELECT pistas_usadas FROM intentos WHERE id = ?", (intento_id,)
        ).fetchone()
        return fila["pistas_usadas"] if fila is not None else 0


def crear_asignacion(alumno_id: int, receta_id: str, origen: str) -> int:
    """Desa una assignació activa i retorna el seu id."""
    if origen not in ORIGENES_ASIGNACION:
        raise ValueError("origen ha de ser 'ia_aceptada' o 'profesor'.")

    with _conexion() as conn:
        cursor = conn.execute(
            """
            INSERT INTO asignaciones (alumno_id, receta_id, origen)
            VALUES (?, ?, ?)
            """,
            (alumno_id, receta_id, origen),
        )
        return int(cursor.lastrowid)


def desactivar_asignacion(alumno_id: int, receta_id: str) -> int:
    """Passa activa=0 les assignacions d'aquesta recepta; retorna files afectades."""
    with _conexion() as conn:
        cursor = conn.execute(
            """
            UPDATE asignaciones SET activa = 0
            WHERE alumno_id = ? AND receta_id = ? AND activa = 1
            """,
            (alumno_id, receta_id),
        )
        return cursor.rowcount


def obtener_asignaciones_activas(alumno_id: int) -> list[dict]:
    """Assignacions actives d'un alumne (per a /alumno, Secció 5.5)."""
    with _conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT id, receta_id, origen, creado_en
            FROM asignaciones
            WHERE alumno_id = ? AND activa = 1
            ORDER BY id
            """,
            (alumno_id,),
        ).fetchall()
    return [dict(fila) for fila in filas]


# Compatibilitat amb els noms anteriors per si ja hi ha imports a routes_auth.py.
normalitzar_class_code = normalizar_class_code
obtenir_o_crear_usuario = obtener_o_crear_usuario
obtenir_usuario_per_id = obtener_usuario_por_id