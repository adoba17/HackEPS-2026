# Propietari: P2 — comptes d'usuari (v2.1, SPEC §5.9).
"""Comptes amb usuari i contrasenya. El rol es tria en registrar-se, no en entrar.

Un compte d'alumne té una fila a `usuarios` per cada classe on s'ha unit (així les
estadístiques per classe no canvien); un compte de professor en té una sola, amb
la classe oberta a `class_code`. Contrasenyes amb PBKDF2 (biblioteca estàndard).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import unicodedata

from backend import db

ITERACIONES = int(os.environ.get("CUINA_PBKDF2_ITER", "200000"))  # els tests en fan servir menys
_USUARIO_VALIDO = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")
_PARAULES = ("crepe", "pasta", "batut", "maduixa", "forn", "olla", "xef", "pa", "salsa", "poma")


# --- Contrasenyes -----------------------------------------------------------

def hash_password(password: str) -> str:
    iteraciones = int(os.environ.get("CUINA_PBKDF2_ITER", ITERACIONES))
    sal = secrets.token_bytes(16)
    clau = hashlib.pbkdf2_hmac("sha256", password.encode(), sal, iteraciones)
    return f"pbkdf2${iteraciones}${sal.hex()}${clau.hex()}"


def verificar_password(password: str, guardat: str) -> bool:
    try:
        _, iteraciones, sal, clau = guardat.split("$")
        calculada = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(sal), int(iteraciones))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculada.hex(), clau)


def normalizar_usuario(usuario: str) -> str:
    return str(usuario or "").strip().lower()


def _slug(nombre: str) -> str:
    sense_accents = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sense_accents.lower())[:20] or "alumne"


def _fila(fila) -> dict | None:
    if fila is None:
        return None
    datos = dict(fila)
    datos.pop("password_hash", None)
    datos["tutoriales"] = json.loads(datos.get("tutoriales") or "[]")
    return datos


# --- Comptes ----------------------------------------------------------------

def crear_cuenta(usuario: str, nombre: str, rol: str, password: str) -> dict:
    """Crea un compte. ValueError (en català) si les dades no són vàlides."""
    usuario_net = normalizar_usuario(usuario)
    nombre_net = str(nombre or "").strip()
    if not nombre_net:
        raise ValueError("Escriu el teu nom.")
    if not _USUARIO_VALIDO.match(usuario_net):
        raise ValueError("El nom d'usuari ha de tenir entre 3 i 30 caràcters: lletres, números, punts o guions, sense espais.")
    if rol not in ("alumno", "profesor"):
        raise ValueError("Tria si ets alumne o professor.")
    if len(password or "") < 4:
        raise ValueError("La contrasenya ha de tenir almenys 4 caràcters.")
    with db._conexion() as conn:
        if conn.execute("SELECT 1 FROM cuentas WHERE usuario = ?", (usuario_net,)).fetchone():
            raise ValueError("Aquest nom d'usuari ja existeix. Prova'n un altre.")
        cursor = conn.execute(
            "INSERT INTO cuentas (usuario, nombre, rol, password_hash) VALUES (?, ?, ?, ?)",
            (usuario_net, nombre_net, rol, hash_password(password)),
        )
        fila = conn.execute("SELECT * FROM cuentas WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _fila(fila)


def autenticar(usuario: str, password: str) -> dict | None:
    with db._conexion(escritura=False) as conn:
        fila = conn.execute("SELECT * FROM cuentas WHERE usuario = ?", (normalizar_usuario(usuario),)).fetchone()
    if fila is None or not verificar_password(password or "", fila["password_hash"]):
        return None
    return _fila(fila)


def obtener_cuenta(cuenta_id) -> dict | None:
    try:
        cid = int(cuenta_id)
    except (TypeError, ValueError):
        return None
    with db._conexion(escritura=False) as conn:
        return _fila(conn.execute("SELECT * FROM cuentas WHERE id = ?", (cid,)).fetchone())


def cuenta_de_usuario(usuario_id) -> dict | None:
    try:
        uid = int(usuario_id)
    except (TypeError, ValueError):
        return None
    with db._conexion(escritura=False) as conn:
        fila = conn.execute(
            "SELECT c.* FROM cuentas c JOIN cuentas_usuarios cu ON cu.cuenta_id = c.id WHERE cu.usuario_id = ?",
            (uid,),
        ).fetchone()
    return _fila(fila)


def _vincular(conn, cuenta_id: int, usuario_id: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO cuentas_usuarios (cuenta_id, usuario_id) VALUES (?, ?)",
        (cuenta_id, usuario_id),
    )


def vincular(cuenta_id: int, usuario_id: int) -> None:
    with db._conexion() as conn:
        _vincular(conn, cuenta_id, usuario_id)


def usuario_en_clase(cuenta: dict, class_code: str) -> dict:
    """Fila d'usuarios d'aquest compte d'alumne a la classe (la crea si cal)."""
    clase = db.normalizar_class_code(class_code)
    with db._conexion() as conn:
        fila = conn.execute(
            """
            SELECT u.id FROM usuarios u JOIN cuentas_usuarios cu ON cu.usuario_id = u.id
            WHERE cu.cuenta_id = ? AND u.class_code = ? AND u.rol = 'alumno'
            """,
            (cuenta["id"], clase),
        ).fetchone()
        if fila is None:
            # Un compte conserva l'avatar de la classe anterior; si és nou, en rep un.
            anterior = conn.execute(
                """
                SELECT u.avatar FROM usuarios u JOIN cuentas_usuarios cu ON cu.usuario_id = u.id
                WHERE cu.cuenta_id = ? AND u.avatar IS NOT NULL ORDER BY u.id DESC LIMIT 1
                """,
                (cuenta["id"],),
            ).fetchone()
            usuario_id = conn.execute(
                "INSERT INTO usuarios (nombre, rol, class_code, avatar) VALUES (?, 'alumno', ?, ?)",
                (cuenta["nombre"], clase, anterior["avatar"] if anterior else db._avatar_libre(conn, clase)),
            ).lastrowid
            _vincular(conn, cuenta["id"], usuario_id)
        else:
            usuario_id = fila["id"]
    return db.obtener_usuario_por_id(usuario_id)


def usuarios_de_cuenta(cuenta_id: int) -> list[int]:
    """Totes les files d'usuarios d'un compte (una per classe)."""
    with db._conexion(escritura=False) as conn:
        filas = conn.execute("SELECT usuario_id FROM cuentas_usuarios WHERE cuenta_id = ?", (int(cuenta_id),)).fetchall()
    return [f["usuario_id"] for f in filas]


def clases_de_cuenta(cuenta_id: int) -> list[str]:
    """Classes on s'ha unit un compte d'alumne (la més recent primer)."""
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            """
            SELECT u.class_code FROM usuarios u JOIN cuentas_usuarios cu ON cu.usuario_id = u.id
            WHERE cu.cuenta_id = ? AND u.rol = 'alumno' ORDER BY u.id DESC
            """,
            (int(cuenta_id),),
        ).fetchall()
    return [f["class_code"] for f in filas]


def usuario_profesor(cuenta: dict) -> dict:
    """L'únic usuari de professor del compte (el crea si cal, sense classe oberta)."""
    with db._conexion() as conn:
        fila = conn.execute(
            """
            SELECT u.id FROM usuarios u JOIN cuentas_usuarios cu ON cu.usuario_id = u.id
            WHERE cu.cuenta_id = ? AND u.rol = 'profesor' ORDER BY u.id LIMIT 1
            """,
            (cuenta["id"],),
        ).fetchone()
        if fila is None:
            usuario_id = conn.execute(
                "INSERT INTO usuarios (nombre, rol, class_code) VALUES (?, 'profesor', '')",
                (cuenta["nombre"],),
            ).lastrowid
            _vincular(conn, cuenta["id"], usuario_id)
        else:
            usuario_id = fila["id"]
    return db.obtener_usuario_por_id(usuario_id)


# --- Tutorial ---------------------------------------------------------------

def tutorial_pendiente(cuenta: dict | None, clau: str) -> bool:
    return cuenta is not None and clau not in cuenta.get("tutoriales", [])


def marcar_tutorial(cuenta_id: int, clau: str, visto: bool = True) -> None:
    cuenta = obtener_cuenta(cuenta_id)
    if cuenta is None:
        return
    claus = [c for c in cuenta["tutoriales"] if c != clau] + ([clau] if visto else [])
    with db._conexion() as conn:
        conn.execute("UPDATE cuentas SET tutoriales = ? WHERE id = ?", (json.dumps(claus), cuenta["id"]))


# --- Comptes en bloc (el professor crea els de la seva classe) ----------------

def _usuario_lliure(conn, base: str) -> str:
    while True:
        candidat = f"{base}{secrets.randbelow(90) + 10}"
        if conn.execute("SELECT 1 FROM cuentas WHERE usuario = ?", (candidat,)).fetchone() is None:
            return candidat


def crear_cuentas_alumnos(nombres: list[str], class_code: str) -> list[dict]:
    """Crea un compte per nom (ja units a la classe). Retorna nom, usuari i contrasenya inicial."""
    creats = []
    for nombre in dict.fromkeys(n.strip() for n in nombres if n and n.strip()):
        with db._conexion(escritura=False) as conn:
            usuario = _usuario_lliure(conn, _slug(nombre))
        password = f"{secrets.choice(_PARAULES)}{secrets.randbelow(900) + 100}"
        cuenta = crear_cuenta(usuario, nombre[:40], "alumno", password)
        usuario_en_clase(cuenta, class_code)
        creats.append({"nombre": cuenta["nombre"], "usuario": usuario, "password": password})
    return creats


def asegurar_cuenta_demo(usuario: str, nombre: str, rol: str, usuario_id: int, password: str = "cuina") -> None:
    """Seed: compte de demostració vinculat a una fila d'usuarios existent (idempotent)."""
    with db._conexion(escritura=False) as conn:
        fila = conn.execute("SELECT id FROM cuentas WHERE usuario = ?", (normalizar_usuario(usuario),)).fetchone()
    cuenta_id = fila["id"] if fila else crear_cuenta(usuario, nombre, rol, password)["id"]
    vincular(cuenta_id, usuario_id)
