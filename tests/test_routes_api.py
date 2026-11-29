"""Tests de POST /api/intentos i les seves rutes (P2, SPEC §5.5 i §5.7).

Aquests tests aïllen el backend amb mocks del contracte de `core.motor` (§5.6).
El flux amb el motor real es prova a `tests/test_integracion_alumno.py`.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from types import SimpleNamespace

import core.motor as motor
import pytest
from asgi_client import ASGIClient
from fastapi.responses import HTMLResponse

from backend import ai, bus, db, routes_api
from backend.main import app

# La fixture mocka bus.publicar: guardem la funció real per al test SSE.
PUBLICAR_REAL = bus.publicar

RECETA = {
    "id": "crepes_n2",
    "nivel": 2,
    "programa": [
        {"id": "b1", "texto": "Afegir 1 farina"},
        {"id": "b4", "texto": "Repetir [ ? ] vegades"},
    ],
}
LINEAS = [  # ids opacs: el fragment rep x1/x2, el motor rep b1/b4
    {"numero": 1, "bloque_id": "x1", "texto": "Afegir 1 farina"},
    {"numero": 4, "bloque_id": "x2", "texto": "Repetir [ ? ] vegades"},
]


@pytest.fixture
def api(tmp_path, monkeypatch):
    db_path = tmp_path / "cuina.db"
    monkeypatch.setenv("CUINA_DB_PATH", str(db_path))

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())
    db.asegurar_clase("3RB")  # l'alumne només entra a classes que existeixen
    http = ASGIClient(app)
    cookies = http.post(
        "/login", {"nombre": "Marc", "class_code": "3rb", "rol": "alumno"}
    ).cookies

    salida = {
        "ok": False,
        "resultado": "grumos",
        "concepto_erroneo": "BUCLE_DE_MENOS",
        "linea_error": "b4",
        "mensaje": "Ui! La massa té grums...",
        "frames": [],
        "explicacion_acierto": None,
    }
    llamadas, eventos, contexto = [], [], []

    monkeypatch.setattr(
        motor, "obtener_receta", lambda rid: RECETA if rid == "crepes_n2" else None,
        raising=False,
    )
    monkeypatch.setattr(
        motor, "ejecutar",
        lambda receta, respuesta: llamadas.append((receta, respuesta)) or dict(salida),
        raising=False,
    )
    monkeypatch.setattr(motor, "aplanar", lambda programa: LINEAS, raising=False)
    monkeypatch.setattr(
        bus, "publicar", lambda clase, evento, datos: eventos.append((clase, evento, datos))
    )
    monkeypatch.setattr(
        routes_api.templates,
        "TemplateResponse",
        lambda **kwargs: contexto.append(kwargs) or HTMLResponse("<div>resultat</div>"),
    )

    return SimpleNamespace(
        http=http, cookies=cookies, db_path=db_path, salida=salida,
        llamadas=llamadas, eventos=eventos, contexto=contexto,
    )


def _filas(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _intentar(api, respuesta='{"huecos": {"H1": 1}}', cookies=None):
    return api.http.post(
        "/api/intentos",
        {
            "receta_id": "crepes_n2",
            "respuesta_json": respuesta,
            "segundos": "12",
        },
        cookies=api.cookies if cookies is None else cookies,
    )


def test_intento_fallido_se_guarda_y_devuelve_fragmento(api):
    response = _intentar(api)
    assert response.status == 200
    assert "<div>resultat</div>" in response.body

    outer = api.contexto[-1]
    assert outer["name"] == "alumno/fragmentos/resultado.html"
    ctx = outer["context"]
    assert ctx["resultado"] == {**api.salida, "linea_error": "x2"}
    assert ctx["linea_error_num"] == 4
    assert ctx["siguiente_receta_id"] is None
    assert api.llamadas[-1][1] == {"huecos": {"H1": 1}}
    assert api.llamadas[-1][0]["programa"][1]["id"] == "b4"  # el motor rep l'id original

    fila = _filas(api.db_path, "SELECT * FROM intentos")[0]
    assert fila[2] == "crepes_n2" and fila[3] == 2
    assert fila[4] == '{"huecos": {"H1": 1}}'
    assert fila[5] == 0 and fila[6] == "grumos"
    assert fila[7] == "BUCLE_DE_MENOS" and fila[8] == "b4"
    assert fila[10] == 12

    clase, evento, datos = api.eventos[-1]
    assert (clase, evento) == ("3RB", "nuevo_intento")
    assert datos == {
        "alumno_id": 1,
        "nombre": "Marc",
        "receta_id": "crepes_n2",
        "correcto": False,
        "resultado": "grumos",
        "concepto_erroneo": "BUCLE_DE_MENOS",
    }


def test_depurar_no_mostra_la_linia_culpable_pero_la_desaa(api, monkeypatch):
    receta = {**RECETA, "tipo": "depurar"}
    monkeypatch.setattr(
        motor, "obtener_receta",
        lambda rid: receta if rid == "crepes_n2" else None, raising=False,
    )
    api.salida.update(linea_error="b4", concepto_erroneo="DENTRO_FUERA_BUCLE")
    assert _intentar(api, '{"linea": "x2", "arreglo": "a1"}').status == 200
    ctx = api.contexto[-1]["context"]
    assert ctx["resultado"]["linea_error"] is None
    assert ctx["linea_error_num"] is None
    assert api.llamadas[-1][1] == {"linea": "b4", "arreglo": "a1"}
    assert _filas(api.db_path, "SELECT linea_error FROM intentos")[0][0] == "b4"


def test_intento_correcto_desactiva_asignacion_y_desbloquea_siguiente(api):
    user_id = int(api.cookies["user_id"])
    db.crear_asignacion(user_id, "crepes_n2", "profesor")
    api.salida.update(
        ok=True, resultado="perfecto", concepto_erroneo=None,
        linea_error=None, explicacion_acierto={"concepto": "Bucle", "python": "for"},
    )

    assert _intentar(api).status == 200
    ctx = api.contexto[-1]["context"]
    assert ctx["linea_error_num"] is None
    assert ctx["siguiente_receta_id"] == "crepes_n3"
    assert _filas(api.db_path, "SELECT correcto FROM intentos")[0][0] == 1
    assert db.obtener_asignaciones_activas(user_id) == []
    assert api.eventos[-1][2]["correcto"] is True


def test_sin_cookie_no_guarda_ni_publica(api):
    response = _intentar(api, cookies={})
    assert response.status == 403
    assert _filas(api.db_path, "SELECT id FROM intentos") == []
    assert api.eventos == []


def test_json_invalido_y_valor_fuera_opciones_son_422(api):
    assert _intentar(api, respuesta="no-es-json").status == 422

    def falla(_receta, _respuesta):
        raise ValueError("Valor fora de les opcions")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(motor, "ejecutar", falla)
    try:
        assert _intentar(api).status == 422
    finally:
        monkeypatch.undo()
    assert _filas(api.db_path, "SELECT id FROM intentos") == []


def test_error_del_motor_no_filtra_ids_de_la_solucio(api, monkeypatch):
    def falla(_receta, _respuesta):
        raise ValueError("'orden' ha de ser una permutació de ['b1', 'b2', 'b3', 'b4']")

    monkeypatch.setattr(motor, "ejecutar", falla, raising=False)
    response = _intentar(api)
    assert response.status == 422
    assert "b1" not in response.body and "'b2'" not in response.body
    assert "La resposta no és vàlida" in response.body


def test_receta_no_encontrada_404(api):
    response = api.http.post(
        "/api/intentos",
        {"receta_id": "no_existe", "respuesta_json": "{}", "segundos": "1"},
        cookies=api.cookies,
    )
    assert response.status == 404
    assert _filas(api.db_path, "SELECT id FROM intentos") == []



def _crear_intento(api, alumno_id=None):
    uid = int(api.cookies["user_id"]) if alumno_id is None else alumno_id
    return db.guardar_intento(
        uid, "crepes_n2", 2, '{"huecos": {"H1": 1}}',
        False, "grumos", "BUCLE_DE_MENOS", "b4",
    )


def test_pistas_tres_niveles_y_limite(api, monkeypatch):
    monkeypatch.setattr(
        ai, "generar_pista",
        lambda *args: {"texto": "Pista de prova", "origen": "fallback"},
    )
    intento_id = _crear_intento(api)
    for nivel in (1, 2, 3):
        response = api.http.post(
            f"/api/intentos/{intento_id}/pista", cookies=api.cookies
        )
        assert response.status == 200
        assert api.contexto[-1]["name"] == "alumno/fragmentos/burbuja_pista.html"
        assert api.contexto[-1]["context"] == {
            "intento_id": intento_id,
            "texto": "Pista de prova",
            "nivel_pista": nivel,
            "quedan": 3 - nivel,
        }
    assert [p["nivel"] for p in db.obtener_pistas(intento_id)] == [1, 2, 3]
    assert db.obtener_intento(intento_id)["pistas_usadas"] == 3
    assert api.http.post(
        f"/api/intentos/{intento_id}/pista", cookies=api.cookies
    ).status == 409


def test_pista_recibe_historial_y_pistas_previas(api, monkeypatch):
    vistos = []

    def generar(_receta, _respuesta, _resultado, _concepto, nivel, previas, historial):
        vistos.append((previas, historial))
        return {"texto": f"Pista {nivel}", "origen": "ia"}

    monkeypatch.setattr(ai, "generar_pista", generar)
    intento_id = _crear_intento(api)
    for _ in range(2):
        assert api.http.post(
            f"/api/intentos/{intento_id}/pista", cookies=api.cookies
        ).status == 200

    assert vistos[1][0] == ["Pista 1"]
    assert vistos[0][1][0]["receta_id"] == "crepes_n2"
    assert {"receta_id", "resultado", "concepto_erroneo"} <= set(vistos[0][1][0])
    assert [p["origen"] for p in db.obtener_pistas(intento_id)] == ["ia", "ia"]


def test_pista_de_otro_alumno_es_403(api):
    otro = db.obtener_o_crear_usuario("Laia", "alumno", "3RB")
    intento_id = _crear_intento(api, alumno_id=otro["id"])
    response = api.http.post(
        f"/api/intentos/{intento_id}/pista", cookies=api.cookies
    )
    assert response.status == 403
    assert db.obtener_pistas(intento_id) == []


def test_stream_sse_entrega_eventos_de_la_clase(api):
    async def prueba():
        response = await routes_api.stream(
            SimpleNamespace(cookies=api.cookies), "3rb"
        )
        assert response.media_type == "text/event-stream"
        iterador = response.body_iterator
        assert await iterador.__anext__() == ": connectat\n\n"
        # Deixem que el generador entri a bus.suscribir abans de publicar.
        tarea = asyncio.create_task(iterador.__anext__())
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        PUBLICAR_REAL("3RB", "nuevo_intento", {"alumno_id": 1})
        mensaje = await tarea
        await iterador.aclose()
        return mensaje

    mensaje = asyncio.run(prueba())
    assert "event: nuevo_intento" in mensaje
    assert '"alumno_id": 1' in mensaje

    assert api.http.get(
        "/api/stream", cookies=api.cookies, query="class_code=4RT"
    ).status == 403
    assert api.http.get(
        "/api/stream", cookies={}, query="class_code=3RB"
    ).status == 403


def test_seed_endpoint_crea_la_clase(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    http = ASGIClient(app)
    response = http.post("/api/seed", query="class_code=3rb")
    assert response.status == 200
    assert json.loads(response.body) == {"ok": True}
    conn = sqlite3.connect(tmp_path / "cuina.db")
    try:
        assert conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 13
    finally:
        conn.close()
