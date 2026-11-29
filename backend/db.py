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

RESULTADOS = ("perfecto", "grumos", "aguado", "salado", "crudo", "incompleto", "equivocado")  # v2.1: equivocado
# v2.3: el que l'alumne pot predir abans de cuinar (sempre les mateixes, per a totes les receptes).
PREDICCIONES = ("perfecto", "grumos", "aguado", "salado", "crudo")
ORIGENES_PISTA = ("ia", "fallback")
ORIGENES_ASIGNACION = ("ia_aceptada", "profesor")
AVATARES = tuple(f"alumne_{i}" for i in range(1, 9))  # static/img/persones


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
          class_code TEXT NOT NULL,
          avatar TEXT                          -- alumnes: AVATARES; professor: NULL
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
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          prediccion TEXT                      -- v2.3: què creia l'alumne que passaria (PREDICCIONES) o NULL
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
        # v2.1 (Secció 5.8): classes que crea i inicia el professor.
        """
        CREATE TABLE IF NOT EXISTS clases (
          id INTEGER PRIMARY KEY,
          codigo TEXT NOT NULL UNIQUE,
          nombre TEXT NOT NULL,
          profesor_id INTEGER REFERENCES usuarios(id),
          estado TEXT NOT NULL DEFAULT 'preparada'
            CHECK (estado IN ('preparada','activa','cerrada')),
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        # v2.1 (Secció 5.9): lliçons del dia de cada classe.
        """
        CREATE TABLE IF NOT EXISTS clase_lecciones (
          clase_codigo TEXT NOT NULL,
          leccion_id TEXT NOT NULL,
          orden INTEGER NOT NULL DEFAULT 0,
          PRIMARY KEY (clase_codigo, leccion_id)
        )
        """,
        # v2.1: comptes d'usuari (usuari + contrasenya); el rol es tria en registrar-se.
        """
        CREATE TABLE IF NOT EXISTS cuentas (
          id INTEGER PRIMARY KEY,
          usuario TEXT NOT NULL UNIQUE COLLATE NOCASE,
          nombre TEXT NOT NULL,
          rol TEXT NOT NULL CHECK (rol IN ('alumno','profesor')),
          password_hash TEXT NOT NULL,
          tutoriales TEXT NOT NULL DEFAULT '[]',
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        # Un compte té un usuari (fila d'usuarios) per classe a la qual s'ha unit.
        """
        CREATE TABLE IF NOT EXISTS cuentas_usuarios (
          cuenta_id INTEGER NOT NULL REFERENCES cuentas(id),
          usuario_id INTEGER NOT NULL UNIQUE REFERENCES usuarios(id)
        )
        """,
        # v2.1: resum de final de classe (IA o pla B).
        """
        CREATE TABLE IF NOT EXISTS resumenes_clase (
          id INTEGER PRIMARY KEY,
          clase_codigo TEXT NOT NULL,
          datos TEXT NOT NULL,
          origen TEXT NOT NULL,
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        # v2.1: classe adaptada per a un alumne (proposta per la IA, revisada pel professor).
        """
        CREATE TABLE IF NOT EXISTS clases_adaptadas (
          id INTEGER PRIMARY KEY,
          alumno_id INTEGER NOT NULL REFERENCES usuarios(id),
          clase_codigo TEXT NOT NULL,
          datos TEXT NOT NULL,
          origen TEXT NOT NULL,
          estado TEXT NOT NULL DEFAULT 'propuesta'
            CHECK (estado IN ('propuesta','aceptada','descartada')),
          creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
    )
    with _conexion() as conn:
        for sql in sentencias:
            conn.execute(sql)
        _migrar_prediccion(conn)
        _migrar_avatar(conn)


def _migrar_prediccion(conn: sqlite3.Connection) -> None:
    """v2.3: afegeix intentos.prediccion a una cuina.db antiga (idempotent)."""
    columnas = {fila[1] for fila in conn.execute("PRAGMA table_info(intentos)")}
    if "prediccion" not in columnas:
        conn.execute("ALTER TABLE intentos ADD COLUMN prediccion TEXT")


def _migrar_avatar(conn: sqlite3.Connection) -> None:
    """Afegeix usuarios.avatar a una cuina.db antiga i en dona un als alumnes que ja hi són."""
    columnas = {fila[1] for fila in conn.execute("PRAGMA table_info(usuarios)")}
    if "avatar" not in columnas:
        conn.execute("ALTER TABLE usuarios ADD COLUMN avatar TEXT")
        conn.execute("UPDATE usuarios SET avatar = 'alumne_' || ((id - 1) % 8 + 1) WHERE rol = 'alumno'")


def _avatar_libre(conn: sqlite3.Connection, clase: str) -> str:
    """L'avatar menys repetit de la classe (a igualtat, el primer)."""
    usos = dict(conn.execute(
        "SELECT avatar, COUNT(*) FROM usuarios WHERE class_code = ? AND rol = 'alumno' GROUP BY avatar",
        (clase,),
    ).fetchall())
    return min(AVATARES, key=lambda a: usos.get(a, 0))


def fijar_avatar(usuario_id: int, avatar: str | None) -> None:
    """Desa l'avatar que ha triat l'alumne; un valor buit o desconegut no canvia res."""
    if avatar not in AVATARES:
        return
    with _conexion() as conn:
        conn.execute("UPDATE usuarios SET avatar = ? WHERE id = ? AND rol = 'alumno'", (avatar, int(usuario_id)))


def avatares_clase(class_code: str) -> dict[int, str]:
    """{alumno_id: avatar} dels alumnes d'una classe (per al dashboard)."""
    with _conexion(escritura=False) as conn:
        filas = conn.execute(
            "SELECT id, avatar FROM usuarios WHERE class_code = ? AND rol = 'alumno'",
            (normalizar_class_code(class_code),),
        ).fetchall()
    return {f["id"]: f["avatar"] for f in filas}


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
                INSERT INTO usuarios (nombre, rol, class_code, avatar)
                VALUES (?, ?, ?, ?)
                """,
                (nombre_net, rol_net, clase_net,
                 _avatar_libre(conn, clase_net) if rol_net == "alumno" else None),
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
            "SELECT id, nombre, rol, class_code, avatar FROM usuarios WHERE id = ?",
            (uid,),
        ).fetchone()

    if fila is None:
        return None
    return {
        "id": fila["id"],
        "nombre": fila["nombre"],
        "role": fila["rol"],
        "class_code": fila["class_code"],
        "avatar": fila["avatar"],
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
    prediccion: str | None = None,
) -> int:
    """Desa un intent segons 5.1 i retorna el seu id (creado_en és DEFAULT)."""
    if resultado not in RESULTADOS:
        raise ValueError(f"resultado no vàlid: {resultado}")
    if prediccion is not None and prediccion not in PREDICCIONES:
        raise ValueError(f"prediccion no vàlida: {prediccion}")

    with _conexion() as conn:
        cursor = conn.execute(
            """
            INSERT INTO intentos
              (alumno_id, receta_id, nivel, respuesta_json, correcto, resultado,
               concepto_erroneo, linea_error, pistas_usadas, segundos, prediccion)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                prediccion,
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


def borrar_datos_clase(class_code: str) -> dict:
    """Esborra intents, pistes i assignacions dels alumnes d'una classe.

    Els usuaris es mantenen (poden tornar a entrar). Tot en una transacció.
    Retorna quantes files s'han esborrat de cada taula.
    """
    clase = normalizar_class_code(class_code)
    alumnos = "SELECT id FROM usuarios WHERE class_code = ?"
    with _conexion() as conn:
        pistas = conn.execute(
            f"DELETE FROM pistas WHERE intento_id IN "
            f"(SELECT id FROM intentos WHERE alumno_id IN ({alumnos}))",
            (clase,),
        ).rowcount
        intentos = conn.execute(
            f"DELETE FROM intentos WHERE alumno_id IN ({alumnos})", (clase,)
        ).rowcount
        asignaciones = conn.execute(
            f"DELETE FROM asignaciones WHERE alumno_id IN ({alumnos})", (clase,)
        ).rowcount
        conn.execute("DELETE FROM clases_adaptadas WHERE clase_codigo = ?", (clase,))
        conn.execute("DELETE FROM resumenes_clase WHERE clase_codigo = ?", (clase,))
    return {"intentos": intentos, "pistas": pistas, "asignaciones": asignaciones}


# --- Classes (v2.1, Secció 5.8) -------------------------------------------------

ESTADOS_CLASE = ("preparada", "activa", "cerrada")
_ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sense 0/O ni 1/I


def _fila_clase(fila) -> dict | None:
    return dict(fila) if fila is not None else None


def obtener_o_crear_profesor(nombre: str) -> dict:
    """Professor identificat només pel nom (seguretat de demo).

    Si n'hi ha diversos amb el mateix nom (BD anteriors a v2.1, un per classe),
    es fa servir el més antic. Un professor nou comença sense classe oberta ('').
    """
    nombre_net = str(nombre or "").strip()
    if not nombre_net:
        raise ValueError("El nom és obligatori.")
    with _conexion() as conn:
        fila = conn.execute(
            """
            SELECT id, nombre, rol, class_code FROM usuarios
            WHERE nombre = ? COLLATE NOCASE AND rol = 'profesor'
            ORDER BY id LIMIT 1
            """,
            (nombre_net,),
        ).fetchone()
        if fila is None:
            cursor = conn.execute(
                "INSERT INTO usuarios (nombre, rol, class_code) VALUES (?, 'profesor', '')",
                (nombre_net,),
            )
            vals = (int(cursor.lastrowid), nombre_net, "")
        else:
            vals = (fila["id"], fila["nombre"], fila["class_code"])
    return {"id": vals[0], "nombre": vals[1], "role": "profesor", "class_code": vals[2]}


def obtener_clase(codigo: str) -> dict | None:
    """Classe pel seu codi (normalitzat a majúscules), o None."""
    with _conexion(escritura=False) as conn:
        fila = conn.execute(
            "SELECT * FROM clases WHERE codigo = ?", (normalizar_class_code(codigo),)
        ).fetchone()
    return _fila_clase(fila)


def _codigo_libre(conn) -> str:
    import secrets

    while True:
        codigo = "".join(secrets.choice(_ALFABETO_CODIGO) for _ in range(4))
        if conn.execute("SELECT 1 FROM clases WHERE codigo = ?", (codigo,)).fetchone() is None:
            return codigo


def crear_clase(
    profesor_id: int | None,
    nombre: str,
    codigo: str | None = None,
    estado: str = "preparada",
) -> dict:
    """Crea una classe. Sense codi, se'n genera un d'únic. ValueError si el codi ja existeix."""
    nombre_net = str(nombre or "").strip()
    if not nombre_net:
        raise ValueError("Cal posar un nom a la classe.")
    if estado not in ESTADOS_CLASE:
        raise ValueError("Estat de classe no vàlid.")
    with _conexion() as conn:
        if codigo is None:
            codigo_net = _codigo_libre(conn)
        else:
            codigo_net = normalizar_class_code(codigo)
            if not codigo_net:
                raise ValueError("El codi de classe és obligatori.")
            if conn.execute("SELECT 1 FROM clases WHERE codigo = ?", (codigo_net,)).fetchone():
                raise ValueError("Aquest codi de classe ja existeix.")
        conn.execute(
            "INSERT INTO clases (codigo, nombre, profesor_id, estado) VALUES (?, ?, ?, ?)",
            (codigo_net, nombre_net, profesor_id, estado),
        )
        fila = conn.execute("SELECT * FROM clases WHERE codigo = ?", (codigo_net,)).fetchone()
    return _fila_clase(fila)


def asegurar_clase(
    codigo: str,
    nombre: str | None = None,
    profesor_id: int | None = None,
    estado: str = "activa",
) -> dict:
    """Retorna la classe del codi i, si no existeix, la crea (seed, demo i tests).

    Si existeix sense propietari i es dona profesor_id, aquest professor la reclama.
    """
    clase = obtener_clase(codigo)
    if clase is None:
        return crear_clase(profesor_id, nombre or normalizar_class_code(codigo), codigo, estado)
    if clase["profesor_id"] is None and profesor_id is not None:
        with _conexion() as conn:
            conn.execute(
                "UPDATE clases SET profesor_id = ? WHERE id = ?", (profesor_id, clase["id"])
            )
        clase = obtener_clase(codigo)
    return clase


def clases_de_profesor(profesor_id: int) -> list[dict]:
    """Classes d'un professor (més noves primer) amb el nombre d'alumnes unit."""
    with _conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT c.*, (
              SELECT COUNT(*) FROM usuarios u
              WHERE u.class_code = c.codigo AND u.rol = 'alumno'
            ) AS n_alumnos
            FROM clases c WHERE c.profesor_id = ?
            ORDER BY c.id DESC
            """,
            (int(profesor_id),),
        ).fetchall()
    return [dict(fila) for fila in filas]


def cambiar_estado_clase(codigo: str, estado: str) -> dict | None:
    """Canvia l'estat (preparada/activa/cerrada) i retorna la classe actualitzada."""
    if estado not in ESTADOS_CLASE:
        raise ValueError("Estat de classe no vàlid.")
    with _conexion() as conn:
        conn.execute(
            "UPDATE clases SET estado = ? WHERE codigo = ?",
            (estado, normalizar_class_code(codigo)),
        )
    return obtener_clase(codigo)


def abrir_clase_profesor(profesor_id: int, codigo: str) -> None:
    """Desa la classe oberta del professor a usuarios.class_code."""
    with _conexion() as conn:
        conn.execute(
            "UPDATE usuarios SET class_code = ? WHERE id = ? AND rol = 'profesor'",
            (normalizar_class_code(codigo), int(profesor_id)),
        )


# --- Lliçons de cada classe (v2.1, Secció 5.9) --------------------------------

LECCIONES_POR_DEFECTO = ("bucles_crepes",)


def lecciones_de_clase(codigo: str) -> list[str]:
    """Lliçons triades per a la classe, en ordre. Sense tria: la de bucles (MVP)."""
    with _conexion(escritura=False) as conn:
        filas = conn.execute(
            "SELECT leccion_id FROM clase_lecciones WHERE clase_codigo = ? ORDER BY orden, leccion_id",
            (normalizar_class_code(codigo),),
        ).fetchall()
    return [f["leccion_id"] for f in filas] or list(LECCIONES_POR_DEFECTO)


def fijar_lecciones_clase(codigo: str, lecciones: list[str]) -> None:
    """Substitueix les lliçons de la classe (l'ordre de la llista és l'ordre del dia)."""
    clase = normalizar_class_code(codigo)
    with _conexion() as conn:
        conn.execute("DELETE FROM clase_lecciones WHERE clase_codigo = ?", (clase,))
        for orden, leccion in enumerate(dict.fromkeys(lecciones)):
            conn.execute(
                "INSERT INTO clase_lecciones (clase_codigo, leccion_id, orden) VALUES (?, ?, ?)",
                (clase, leccion, orden),
            )


# Compatibilitat amb els noms anteriors per si ja hi ha imports a routes_auth.py.
normalitzar_class_code = normalizar_class_code
obtenir_o_crear_usuario = obtener_o_crear_usuario
obtenir_usuario_per_id = obtener_usuario_por_id