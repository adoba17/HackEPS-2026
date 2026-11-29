"""Tests de la capa de BD (P2). No necessiten xarxa ni altres mòduls.

Executar: python3 -m pytest -q tests/test_db.py
"""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend import db


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """BD nova i aïllada per a cada test, via CUINA_DB_PATH."""
    path = tmp_path / "cuina.db"
    monkeypatch.setenv("CUINA_DB_PATH", str(path))
    db.crear_tablas()
    return path


def _columnas(path: sqlite3.Connection, tabla: str) -> list[str]:
    return [fila[1] for fila in path.execute(f"PRAGMA table_info({tabla})")]


def test_get_db_path(db_path, monkeypatch):
    assert db.get_db_path() == db_path
    monkeypatch.delenv("CUINA_DB_PATH")
    assert db.get_db_path() == db.DEFAULT_DB_PATH


def test_crear_tablas_esquema_5_1_idempotent(db_path):
    db.crear_tablas()  # cridar dues vegades no ha de fallar

    conn = sqlite3.connect(db_path)
    try:
        assert _columnas(conn, "usuarios") == ["id", "nombre", "rol", "class_code", "avatar"]
        assert _columnas(conn, "intentos") == [
            "id", "alumno_id", "receta_id", "nivel", "respuesta_json", "correcto",
            "resultado", "concepto_erroneo", "linea_error", "pistas_usadas",
            "segundos", "creado_en", "prediccion",
        ]
        assert _columnas(conn, "pistas") == [
            "id", "intento_id", "nivel", "texto", "origen", "creado_en",
        ]
        assert _columnas(conn, "asignaciones") == [
            "id", "alumno_id", "receta_id", "origen", "activa", "creado_en",
        ]

        defaults = {
            fila[1]: fila[4]
            for fila in conn.execute("PRAGMA table_info(intentos)")
        }
        assert defaults["pistas_usadas"] == "0"
        assert defaults["creado_en"] == "CURRENT_TIMESTAMP"
        activa = {
            fila[1]: fila[4]
            for fila in conn.execute("PRAGMA table_info(asignaciones)")
        }
        assert activa["activa"] == "1"

        for tabla in ("intentos", "pistas", "asignaciones"):
            assert conn.execute(f"PRAGMA foreign_key_list({tabla})").fetchall()
    finally:
        conn.close()


def test_usuario_normalitzat_i_busqueda_case_insensitive(db_path):
    user = db.obtenir_o_crear_usuario("Marc", "Alumno", "3rb")
    assert user == {"id": user["id"], "nombre": "Marc", "role": "alumno", "class_code": "3RB"}

    # El login pot arribar en minúscules i amb espais: ha de trobar el mateix usuari
    mateix = db.obtener_o_crear_usuario("  marc ", " alumno ", "3rb")
    assert mateix["id"] == user["id"]
    assert mateix["nombre"] == "Marc"  # es retorna el nom desat, no l'entrant

    conn = sqlite3.connect(db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 1
    finally:
        conn.close()

    assert db.obtener_usuario_por_id(user["id"]) == {**user, "avatar": "alumne_1"}
    assert db.obtener_usuario_por_id(str(user["id"]))["id"] == user["id"]  # cookie -> string
    assert db.obtener_usuario_por_id(999) is None
    assert db.obtener_usuario_por_id("no-es-un-id") is None


def test_validacions_usuari(db_path):
    with pytest.raises(ValueError, match="nom"):
        db.obtener_o_crear_usuario("   ", "alumno", "3RB")
    with pytest.raises(ValueError, match="rol"):
        db.obtener_o_crear_usuario("Marc", "direktor", "3RB")
    with pytest.raises(ValueError, match="classe"):
        db.obtener_o_crear_usuario("Marc", "alumno", "   ")


def test_intentos_guardat_i_resultat_validat(db_path):
    user = db.obtener_o_crear_usuario("Marc", "alumno", "3RB")
    intento_id = db.guardar_intento(
        user["id"], "crepes_n2", 2, '{"huecos": {"H1": 4}}',
        correcto=False, resultado="aguado", concepto_erroneo="BUCLE_DE_MAS",
        linea_error="b4", segundos=12,
    )

    fila = db.obtener_intento(intento_id)
    assert fila["alumno_id"] == user["id"]
    assert fila["respuesta_json"] == '{"huecos": {"H1": 4}}'
    assert fila["correcto"] == 0
    assert fila["resultado"] == "aguado"
    assert fila["concepto_erroneo"] == "BUCLE_DE_MAS"
    assert fila["linea_error"] == "b4"
    assert fila["pistas_usadas"] == 0
    assert fila["segundos"] == 12
    assert fila["creado_en"]

    with pytest.raises(ValueError, match="resultado"):
        db.guardar_intento(user["id"], "crepes_n2", 2, "{}", True, "explosion")

    conn = sqlite3.connect(db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM intentos").fetchone()[0] == 1
    finally:
        conn.close()


def test_pistas_incrementen_contador_i_validen_origen(db_path):
    user = db.obtener_o_crear_usuario("Marc", "alumno", "3RB")
    intento_id = db.guardar_intento(
        user["id"], "crepes_n2", 2, "{}", False, "grumos",
        concepto_erroneo="BUCLE_DE_MENOS", linea_error="b4",
    )

    assert db.contar_pistas(intento_id) == 0
    assert db.guardar_pista(intento_id, 1, "Quantes vegades has remenat?", "fallback") == 1
    assert db.guardar_pista(intento_id, 2, "Fixa't en la línia 4.", "ia") == 2
    assert db.contar_pistas(intento_id) == 2
    assert db.obtener_intento(intento_id)["pistas_usadas"] == 2

    with pytest.raises(ValueError, match="origen"):
        db.guardar_pista(intento_id, 3, "Analogia", "lluna")
    with pytest.raises(ValueError, match="nivell"):
        db.guardar_pista(intento_id, 4, "Analogia", "ia")


def test_foreign_keys_actius(db_path):
    with pytest.raises(sqlite3.IntegrityError):
        db.guardar_intento(999, "crepes_n2", 2, "{}", False, "grumos")

    user = db.obtener_o_crear_usuario("Marc", "alumno", "3RB")
    intento_id = db.guardar_intento(user["id"], "crepes_n2", 2, "{}", False, "grumos")
    with pytest.raises(sqlite3.IntegrityError):
        db.guardar_pista(999999, 1, "Pista", "fallback")
    assert db.obtener_intento(intento_id) is not None


def test_asignaciones_actives_i_desactivacio(db_path):
    user = db.obtener_o_crear_usuario("Marc", "alumno", "3RB")
    db.crear_asignacion(user["id"], "batuts_2b", "profesor")
    db.crear_asignacion(user["id"], "crepes_n3", "ia_aceptada")

    assert [a["receta_id"] for a in db.obtener_asignaciones_activas(user["id"])] == [
        "batuts_2b", "crepes_n3",
    ]
    assert db.desactivar_asignacion(user["id"], "batuts_2b") == 1
    assert [a["receta_id"] for a in db.obtener_asignaciones_activas(user["id"])] == ["crepes_n3"]
    assert db.desactivar_asignacion(user["id"], "batuts_2b") == 0  # ja desactivada

    with pytest.raises(ValueError, match="origen"):
        db.crear_asignacion(user["id"], "batuts_2b", "ia")


def test_concurrencia_get_or_create_un_sol_usuari(db_path):
    """24 intents simultanis amb el mateix nom no han de crear duplicats."""

    def crear(_):
        return db.obtener_o_crear_usuario("Marc", "alumno", "3rb")["id"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(crear, range(24)))

    assert len(set(ids)) == 1
    conn = sqlite3.connect(db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 1
    finally:
        conn.close()