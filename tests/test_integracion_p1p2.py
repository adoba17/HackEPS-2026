"""Integració real P1+P2: motor, BD, IA fallback, pistes, SSE i contracte del seed.

No es mocken les funcions de core.motor: s'executa el codi de P1 tal com quedarà
en producció. Només s'intercepta el render (els fragments són de P3) i es
capturen els esdeveniments del bus.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import core.motor as motor
import pytest
from asgi_client import ASGIClient
from fastapi.responses import HTMLResponse

from backend import ai, bus, db, routes_api, seed
from backend.main import app


@pytest.fixture
def integro(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(ai, "_CACHE_INFORME", {})

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())

    eventos = []
    publicar_real = bus.publicar

    def publicar(class_code, evento, datos):
        eventos.append((class_code, evento, datos))
        return publicar_real(class_code, evento, datos)

    monkeypatch.setattr(bus, "publicar", publicar)

    contextos = []
    monkeypatch.setattr(
        routes_api.templates,
        "TemplateResponse",
        lambda **kwargs: contextos.append(kwargs) or HTMLResponse("<fragment/>"),
    )

    http = ASGIClient(app)
    cookies = http.post(
        "/login", {"nombre": "Marc", "class_code": "3rb", "rol": "alumno"}
    ).cookies
    return SimpleNamespace(
        http=http, cookies=cookies, db_path=tmp_path / "cuina.db",
        eventos=eventos, contextos=contextos,
    )


def intentar(integro, respuesta, receta_id="crepes_n2", segundos="12"):
    return integro.http.post("/api/intentos", {
        "receta_id": receta_id,
        "respuesta_json": json.dumps(respuesta),
        "segundos": segundos,
    }, cookies=integro.cookies)


def test_flujo_real_fallo_y_tres_pistas(integro):
    response = intentar(integro, {"huecos": {"H1": 1}})
    assert response.status == 200
    ctx = integro.contextos[-1]["context"]
    resultado = ctx["resultado"]
    assert (resultado["resultado"], resultado["concepto_erroneo"]) == (
        "grumos", "BUCLE_DE_MENOS"
    )
    assert resultado["linea_error"] == "b4" and ctx["linea_error_num"] == 4
    assert resultado["mensaje"] == "Ui! La massa té grums..."
    assert ctx["siguiente_receta_id"] is None
    intento_id = ctx["intento_id"]

    receta = motor.obtener_receta("crepes_n2")
    for nivel in (1, 2, 3):
        r = integro.http.post(
            f"/api/intentos/{intento_id}/pista", cookies=integro.cookies
        )
        assert r.status == 200
        pctx = integro.contextos[-1]["context"]
        assert pctx == {
            "intento_id": intento_id,
            "texto": receta["pistas_fallback"][nivel - 1],
            "nivel_pista": nivel,
            "quedan": 3 - nivel,
        }

    pistas = db.obtener_pistas(intento_id)
    assert [p["nivel"] for p in pistas] == [1, 2, 3]
    assert [p["origen"] for p in pistas] == ["fallback"] * 3
    assert integro.http.post(
        f"/api/intentos/{intento_id}/pista", cookies=integro.cookies
    ).status == 409


def test_flujo_real_acierto_desbloquea_y_desactiva(integro):
    user_id = int(integro.cookies["user_id"])
    db.crear_asignacion(user_id, "crepes_n2", "profesor")

    response = intentar(integro, {"huecos": {"H1": 3}})
    assert response.status == 200
    ctx = integro.contextos[-1]["context"]
    assert ctx["resultado"]["ok"] is True
    assert ctx["resultado"]["resultado"] == "perfecto"
    assert ctx["resultado"]["explicacion_acierto"]["python"].startswith("for i in range(3)")
    assert ctx["linea_error_num"] is None
    assert ctx["siguiente_receta_id"] == "crepes_n3"
    assert db.obtener_asignaciones_activas(user_id) == []
    assert integro.eventos[-1][2]["correcto"] is True
    with db._conexion(escritura=False) as conn:
        assert conn.execute("SELECT correcto FROM intentos").fetchone()[0] == 1


def test_recepta_inexistente_es_404_con_el_motor_real(integro):
    response = intentar(integro, {}, receta_id="no_existe")
    assert response.status == 404
    assert "Recepta no trobada" in response.body

    user_id = int(integro.cookies["user_id"])
    intento_id = db.guardar_intento(
        user_id, "no_existe", 1, "{}", False, "crudo", None, None
    )
    assert integro.http.post(
        f"/api/intentos/{intento_id}/pista", cookies=integro.cookies
    ).status == 404


def test_semilla_es_coherente_con_el_simulador_de_p1(integro):
    seed.seed_clase("3RB")
    with db._conexion(escritura=False) as conn:
        filas = conn.execute(
            "SELECT receta_id, respuesta_json, correcto, resultado, "
            "concepto_erroneo, linea_error FROM intentos ORDER BY id"
        ).fetchall()

    assert len(filas) == 18
    for fila in filas:
        receta = motor.obtener_receta(fila["receta_id"])
        simulado = motor.ejecutar(receta, json.loads(fila["respuesta_json"]))
        assert simulado["ok"] == bool(fila["correcto"]), dict(fila)
        assert simulado["resultado"] == fila["resultado"], dict(fila)
        assert simulado["concepto_erroneo"] == fila["concepto_erroneo"], dict(fila)
        assert simulado["linea_error"] == fila["linea_error"], dict(fila)


def test_sse_real_entrega_el_intento_del_endpoint(integro):
    async def prueba():
        response = await routes_api.stream(
            SimpleNamespace(cookies=integro.cookies), "3rb"
        )
        assert response.media_type == "text/event-stream"
        iterador = response.body_iterator
        assert await iterador.__anext__() == ": connectat\n\n"
        tarea = asyncio.create_task(iterador.__anext__())
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        # El client ASGI fa servir asyncio.run: el cridem en un fil per no
        # tancar el bucle on ja estem escoltant l'SSE.
        resultado = await asyncio.to_thread(
            intentar, integro, {"huecos": {"H1": 1}}
        )
        mensaje = await asyncio.wait_for(tarea, timeout=3)
        await iterador.aclose()
        return resultado, mensaje

    resultado, mensaje = asyncio.run(prueba())
    assert resultado.status == 200
    assert "event: nuevo_intento" in mensaje
    assert '"resultado": "grumos"' in mensaje
    assert integro.eventos[-1][0] == "3RB"
