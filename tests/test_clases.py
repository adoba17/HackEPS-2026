"""Tests del sistema de classes (v2.1, SPEC §5.8): crear, sala d'espera, iniciar, acabar.

BD temporal, cap mock de rutes ni de plantilles. Els events SSE es capturen
substituint bus.publicar.
"""

from __future__ import annotations

import asyncio
import re

import pytest
from asgi_client import ASGIClient

from backend import ai, bus, db
from backend.main import app


@pytest.fixture
def entorn(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    monkeypatch.setattr(ai, "_cliente", lambda: None)
    ai._CACHE_INFORME.clear()
    eventos = []
    monkeypatch.setattr(bus, "publicar", lambda clase, evento, datos: eventos.append((clase, evento, datos)))

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())
    yield ASGIClient(app), eventos
    ai._CACHE_INFORME.clear()


def _login(http, nombre, rol, class_code=""):
    return http.post("/login", {"nombre": nombre, "class_code": class_code, "rol": rol})


def _crear_clase(http, prof, nombre):
    r = http.post("/profesor/clases", {"nombre": nombre}, cookies=prof)
    assert r.status == 303 and r.header("location") == "/profesor"
    return r.cookies["class_code"]


def test_professor_crea_classe_i_els_alumnes_s_uneixen(entorn):
    http, eventos = entorn

    # Professor nou, sense codi: va a "Les meves classes"
    r = _login(http, "Anna", "profesor")
    assert r.status == 303
    prof = r.cookies
    assert prof["class_code"] in ("", '""')  # cap classe oberta encara
    r = http.get("/profesor", cookies=prof)
    assert r.status == 303 and r.header("location") == "/profesor/clases"
    r = http.get("/profesor/clases", cookies=prof)
    assert r.status == 200 and "Encara no has creat cap classe" in r.body

    # Crea una classe: codi automàtic de 4 caràcters, en sala d'espera
    codigo = _crear_clase(http, prof, "3r ESO B")
    assert re.fullmatch(r"[A-HJ-NP-Z2-9]{4}", codigo)
    clase = db.obtener_clase(codigo)
    anna = db.obtener_o_crear_profesor("Anna")
    assert clase["nombre"] == "3r ESO B" and clase["estado"] == "preparada"
    assert clase["profesor_id"] == anna["id"] and anna["class_code"] == codigo
    prof = {**prof, "class_code": codigo}

    r = http.get("/profesor", cookies=prof)
    assert r.status == 200 and "3r ESO B" in r.body and codigo in r.body
    assert "Iniciar la classe" in r.body

    # Codi inexistent: error en català i cap usuari creat
    r = _login(http, "Pol", "alumno", "ZZZZ")
    assert r.status == 400 and r.header("location") is None
    assert "No hi ha cap classe amb el codi ZZZZ" in r.body
    assert http.post("/login", {"nombre": "Pol", "class_code": "", "rol": "alumno"}).header("location") is None

    # L'alumne s'uneix (codi en minúscules) i el professor ho veu en directe
    r = _login(http, "Pol", "alumno", codigo.lower())
    assert r.status == 303 and r.header("location") == "/alumno"
    pol = r.cookies
    assert eventos[-1][0] == codigo and eventos[-1][1] == "alumno_unido"
    assert eventos[-1][2]["nombre"] == "Pol"

    r = http.get("/alumno", cookies=pol)
    assert "Esperant que el professor comenci la classe" in r.body
    assert 'http-equiv="refresh"' in r.body  # pla B si l'SSE falla
    assert 'id="comandas"' not in r.body
    assert http.get("/alumno/cocina/crepes_n1", cookies=pol).status == 303

    r = http.get("/profesor/fragmento/clase", cookies=prof)
    assert "Sala d&#39;espera" in r.body or "Sala d'espera" in r.body
    assert "1 alumne connectat" in r.body and "Pol" in r.body

    # El professor inicia la classe: l'alumne ja pot cuinar
    r = http.post(f"/profesor/clases/{codigo}/estado", {"estado": "activa"}, cookies=prof)
    assert r.status == 303
    assert eventos[-1][:2] == (codigo, "clase_iniciada")
    assert db.obtener_clase(codigo)["estado"] == "activa"
    r = http.get("/alumno", cookies=pol)
    assert 'id="comandas"' in r.body and "Esperant" not in r.body
    assert http.get("/alumno/cocina/crepes_n1", cookies=pol).status == 200


def test_diverses_classes_aillades(entorn):
    http, _ = entorn
    prof = _login(http, "Anna", "profesor").cookies
    primera = _crear_clase(http, prof, "3r ESO B")
    db.cambiar_estado_clase(primera, "activa")
    _login(http, "Pol", "alumno", primera)

    segona = _crear_clase(http, prof, "4t ESO A")
    assert segona != primera
    prof = {**prof, "class_code": segona}
    assert db.obtener_o_crear_profesor("Anna")["class_code"] == segona

    r = http.get("/profesor/clases", cookies=prof)
    assert "3r ESO B" in r.body and "4t ESO A" in r.body and "oberta ara" in r.body
    assert "1 alumne" in r.body  # la primera té en Pol

    # La segona classe no veu els alumnes de la primera
    r = http.get("/profesor/fragmento/clase", cookies=prof)
    assert "Pol" not in r.body and "0 alumnes connectats" in r.body

    # Tornar a obrir la primera
    r = http.post(f"/profesor/clases/{primera}/obrir", cookies=prof)
    assert r.status == 303 and r.cookies["class_code"] == primera
    r = http.get("/profesor/fragmento/clase", cookies={**prof, "class_code": primera})
    assert "Pol" in r.body


def test_classes_d_altres_professors_i_sense_classe(entorn):
    http, _ = entorn
    anna = _login(http, "Anna", "profesor").cookies
    codigo = _crear_clase(http, anna, "3r ESO B")

    bernat = _login(http, "Bernat", "profesor").cookies
    assert http.post(f"/profesor/clases/{codigo}/obrir", cookies=bernat).status == 404
    assert http.post(f"/profesor/clases/{codigo}/estado", {"estado": "cerrada"}, cookies=bernat).status == 404
    r = _login(http, "Bernat", "profesor", codigo)
    assert r.header("location") is None and "d'una classe d'un altre professor" in r.body.replace("&#39;", "'")

    # Sense classe oberta, les API del professor responen 409 i els fragments envien a triar classe
    assert http.post("/api/profesor/informe", cookies=bernat).status == 409
    r = http.get("/profesor/fragmento/clase", cookies=bernat)
    assert r.status == 204 and r.header("hx-redirect") == "/profesor/clases"

    # Un professor que escriu un codi lliure crea aquella classe (com 3RB)
    r = _login(http, "Bernat", "profesor", "2bx")
    assert r.status == 303 and r.cookies["class_code"] == "2BX"
    assert db.obtener_clase("2BX")["profesor_id"] == db.obtener_o_crear_profesor("Bernat")["id"]

    # Crear sense nom: error
    r = http.post("/profesor/clases", {"nombre": "  "}, cookies=bernat)
    assert r.status == 422 and "Cal posar un nom a la classe" in r.body


def test_acabar_i_reobrir_classe(entorn):
    http, eventos = entorn
    prof = _login(http, "Anna", "profesor").cookies
    codigo = _crear_clase(http, prof, "3r ESO B")
    http.post(f"/profesor/clases/{codigo}/estado", {"estado": "activa"}, cookies=prof)
    pol = _login(http, "Pol", "alumno", codigo).cookies

    r = http.post(f"/profesor/clases/{codigo}/estado", {"estado": "cerrada"}, cookies=prof)
    assert r.status == 303 and eventos[-1][:2] == (codigo, "clase_cerrada")
    r = http.get("/alumno", cookies=pol)
    assert "La classe s&#39;ha acabat" in r.body or "La classe s'ha acabat" in r.body
    assert 'http-equiv="refresh"' not in r.body
    r = _login(http, "Nil", "alumno", codigo)
    assert r.header("location") is None and "ja s" in r.body and "acabat" in r.body
    r = http.get("/profesor", cookies={**prof, "class_code": codigo})
    assert "Reobrir la classe" in r.body

    assert http.post(f"/profesor/clases/{codigo}/estado", {"estado": "inventat"}, cookies=prof).status == 422
    http.post(f"/profesor/clases/{codigo}/estado", {"estado": "activa"}, cookies=prof)
    assert _login(http, "Nil", "alumno", codigo).header("location") == "/alumno"


def test_seed_crea_la_classe_3rb_activa(entorn):
    http, _ = entorn
    http.post("/api/seed", query="class_code=3RB")
    clase = db.obtener_clase("3RB")
    assert clase["estado"] == "activa"
    assert clase["profesor_id"] == db.obtener_o_crear_profesor("Professor")["id"]
    r = _login(http, "Professor", "profesor", "3RB")
    assert r.header("location") == "/profesor"
    assert "12 alumnes" in http.get("/profesor/clases", cookies=r.cookies).body
