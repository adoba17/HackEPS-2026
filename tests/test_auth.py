"""Tests d'arrencada i autenticació (P2).

No necessiten xarxa ni el client de test de Starlette (que exigiria httpx):
fan crides ASGI directes amb asyncio.run. Executar:
    python3 -m pytest -q tests/test_auth.py
"""

from __future__ import annotations

import asyncio
import sqlite3

import pytest
from asgi_client import ASGIClient

from backend import db
from backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    """BD aïllada per test i lifespan de main.py executat."""
    db_path = tmp_path / "cuina.db"
    monkeypatch.setenv("CUINA_DB_PATH", str(db_path))

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())
    db.asegurar_clase("3RB")  # l'alumne només entra a classes que existeixen
    return ASGIClient(app), db_path


def _filas(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def test_lifespan_crea_les_quatre_taules(client):
    _, db_path = client
    tablas = {
        fila[0]
        for fila in _filas(
            db_path, "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert {"usuarios", "intentos", "pistas", "asignaciones"} <= tablas


def test_get_sense_cookie_mostra_login(client):
    http, _ = client
    response = http.get("/")
    assert response.status == 200
    assert "text/html" in response.header("content-type")


def test_login_alumno_des_cookies_i_redirigeix(client):
    http, db_path = client
    response = http.post(
        "/login", {"nombre": "Marc", "class_code": "3rb", "rol": "alumno"}
    )
    assert response.status == 303
    assert response.header("location") == "/alumno"
    assert set(response.cookies) == {"user_id", "nombre", "role", "class_code"}
    assert response.cookies["role"] == "alumno"
    assert response.cookies["class_code"] == "3RB"
    assert _filas(db_path, "SELECT rol FROM usuarios") == [("alumno",)]


def test_login_profesor_redirigeix_al_dashboard(client):
    http, _ = client
    response = http.post(
        "/login", {"nombre": "Professor", "class_code": "3RB", "rol": "profesor"}
    )
    assert response.status == 303
    assert response.header("location") == "/profesor"
    assert response.cookies["role"] == "profesor"


def test_get_amb_cookie_redirigeix_segons_el_rol_de_la_bd(client):
    http, _ = client
    alumno = http.post(
        "/login", {"nombre": "Marc", "class_code": "3RB", "rol": "alumno"}
    ).cookies
    profesor = http.post(
        "/login", {"nombre": "Professor", "class_code": "3RB", "rol": "profesor"}
    ).cookies

    assert http.get("/", cookies={"user_id": alumno["user_id"]}).header("location") == "/alumno"
    assert http.get("/", cookies={"user_id": profesor["user_id"]}).header("location") == "/profesor"

    # La cookie 'role' no és de fiar: el rol es llegeix sempre de la BD.
    manipulada = {"user_id": alumno["user_id"], "role": "profesor"}
    assert http.get("/", cookies=manipulada).header("location") == "/alumno"


def test_login_repetit_no_duplica_usuari(client):
    http, db_path = client
    for nombre in ("Marc", "  marc ", "MARC"):
        response = http.post(
            "/login", {"nombre": nombre, "class_code": " 3rb ", "rol": "alumno"}
        )
        assert response.status == 303
        assert response.cookies["user_id"] == "1"
    assert len(_filas(db_path, "SELECT id FROM usuarios")) == 1


def test_rol_invalid_no_crea_usuari(client):
    http, db_path = client
    response = http.post(
        "/login", {"nombre": "Marc", "class_code": "3RB", "rol": "direktor"}
    )
    assert response.status == 400  # torna el formulari amb l'error, sense crear l'usuari
    assert response.header("location") is None
    assert _filas(db_path, "SELECT id FROM usuarios") == []
