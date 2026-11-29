"""Test d'integració P3: flux de l'alumne de punta a punta (SPEC §5.4, §5.5, §5.7).

Sense mocks del motor ni de les plantilles: BD temporal, motor real i IA en
mode fallback (sense xarxa). Fa servir el client ASGI de tests/asgi_client.py
(no cal httpx).
"""

from __future__ import annotations

import asyncio
import json
import re

import pytest
from asgi_client import ASGIClient

from backend import ai, db
from backend.ids_publicos import mapa_ids
from backend.main import app
from core import motor

# Paraules que mai poden aparèixer a l'HTML de l'alumne (SPEC §1 i §5.7).
PROHIBIDAS_HTML = (
    "reglas", "prohibidas", "correcto", "programa_corregido",
    "linea_erronea", "pistas_fallback", "concepto_erroneo",
)


@pytest.fixture
def http(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    monkeypatch.setattr(ai, "_cliente", lambda: None)  # pistes sempre fallback

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())
    db.asegurar_clase("3RB")  # l'alumne només entra a classes que existeixen
    return ASGIClient(app)


def _login(http, nombre="Laia", rol="alumno"):
    r = http.post("/login", {"nombre": nombre, "class_code": "3rb", "rol": rol})
    assert r.status == 303
    return r.cookies


def _intentar(http, cookies, receta_id, respuesta):
    r = http.post(
        "/api/intentos",
        {"receta_id": receta_id, "respuesta_json": json.dumps(respuesta), "segundos": "15"},
        cookies=cookies,
    )
    assert r.status == 200, r.body
    return r


def _intento_id(html):
    m = re.search(r"/api/intentos/(\d+)/pista", html)
    assert m, "el fragment ha de tenir el botó de pista"
    return int(m.group(1))


def _sin_fugas(html):
    for paraula in PROHIBIDAS_HTML:
        assert paraula not in html, f"fuga a l'HTML: {paraula}"
    assert not re.search(
        r'(?:data-(?:bloque-id|pieza|arreglo)|value)="[bfhp]\d+[a-z]*"', html
    ), "fuga: id intern a l'HTML"


def test_flux_complet_alumne(http):
    # 1. Seed de la classe 3RB
    r = http.post("/api/seed", query="class_code=3RB")
    assert r.status == 200 and json.loads(r.body) == {"ok": True}

    # 2. Login d'alumne (nou, sense historial)
    cookies = _login(http, "Gina")
    assert cookies["role"] == "alumno" and cookies["class_code"] == "3RB"

    # 3. GET /alumno: n1 disponible, n2 i n3 bloquejades
    r = http.get("/alumno", cookies=cookies)
    assert r.status == 200
    assert 'id="comandas"' in r.body
    assert 'href="/alumno/cocina/crepes_n1"' in r.body
    assert 'href="/alumno/cocina/crepes_n3"' not in r.body
    assert "Bloquejada" in r.body
    assert "Properament" in r.body  # dies 1 i 3

    # 4. crepes_n1 correcte desbloqueja crepes_n2
    r = _intentar(http, cookies, "crepes_n1", {"orden": ["b1", "b2", "b3", "b4", "b5", "b6"]})
    assert "olla--perfecto" in r.body
    assert 'href="/alumno/cocina/crepes_n2"' in r.body

    # 5. Cuina de crepes_n2 sense fuites de solució
    r = http.get("/alumno/cocina/crepes_n2", cookies=cookies)
    assert r.status == 200
    _sin_fugas(r.body)
    assert 'id="receta"' in r.body and 'id="olla"' in r.body
    assert 'id="resultado"' in r.body and 'id="pista"' in r.body
    assert 'hx-post="/api/intentos"' in r.body
    assert 'name="respuesta_json"' in r.body and 'name="segundos"' in r.body
    for valor in (1, 3, 4):
        assert f'name="hueco-H1" value="{valor}"' in r.body
    assert "range(3)" not in r.body  # l'explicació només arriba en encertar
    assert "Crepes perfectes" not in r.body  # ni els missatges

    # 6. Intent H1=1 -> grums, línia culpable x4 (id opac) ressaltada
    r = _intentar(http, cookies, "crepes_n2", {"huecos": {"H1": 1}})
    _sin_fugas(r.body)
    assert "olla--grumos" in r.body
    assert "linea--error" in r.body
    assert '[data-bloque-id="x4"] > .pas' in r.body
    assert "La massa té grums" in r.body
    assert 'class="frame olla--' in r.body and "--i: 0" in r.body
    assert "Necessito una pista" in r.body
    assert "Següent nivell" not in r.body
    intento = _intento_id(r.body)

    # 7. Demanar una pista -> bombolla, nivell 1, en queden 2
    r = http.post(f"/api/intentos/{intento}/pista", cookies=cookies)
    assert r.status == 200
    assert "Pista 1 de 3" in r.body
    assert "Et queden 2 pistes" in r.body
    texto = re.search(r'bombolla__text--pista">(.*?)</p>', r.body, re.S).group(1).strip()
    assert texto
    _sin_fugas(r.body)

    # 8. Intent H1=3 -> perfecte, explicació amb Python i enllaç a n3
    r = _intentar(http, cookies, "crepes_n2", {"huecos": {"H1": 3}})
    assert "olla--perfecto" in r.body
    assert "range(3)" in r.body
    assert 'href="/alumno/cocina/crepes_n3"' in r.body
    assert "Necessito una pista" not in r.body

    # 9. crepes_n3: la cuina no revela la línia; error sense ressaltar-la; correcte
    r = http.get("/alumno/cocina/crepes_n3", cookies=cookies)
    assert r.status == 200
    _sin_fugas(r.body)
    mapa = mapa_ids(motor.obtener_receta("crepes_n3"), int(cookies["user_id"]))
    z_correcte = mapa["a1"]  # barrejat amb el salt d'aquest alumne
    assert "cocina--depurar" in r.body
    assert 'name="arreglo" value="' + z_correcte + '"' in r.body
    assert 'name="arreglo" value="a1"' not in r.body

    r = _intentar(http, cookies, "crepes_n3", {"linea": "x1", "arreglo": z_correcte})
    assert "olla--salado" in r.body
    # La línia culpable (b4s, opac x7) no arriba al navegador: ni selector ni llegenda.
    assert "cocina--depurar" not in r.body and "llegenda" not in r.body
    _sin_fugas(r.body)

    r = _intentar(http, cookies, "crepes_n3", {"linea": "x7", "arreglo": z_correcte})
    assert "olla--perfecto" in r.body
    assert "Tornar a les comandes" in r.body
    assert "b3s" not in r.body  # bloc de la recepta corregida, també opac
    _sin_fugas(r.body)

    # 10. Inici: els 3 nivells completats
    r = http.get("/alumno", cookies=cookies)
    assert r.body.count("tiquet--completada") == 3


def test_comanda_especial_del_xef(http):
    cookies = _login(http, "Marc")
    r = http.get("/alumno/cocina/batuts_2b", cookies=cookies)
    assert r.status == 303  # sense assignació no s'hi pot entrar

    db.crear_asignacion(int(cookies["user_id"]), "batuts_2b", "ia_aceptada")
    r = http.get("/alumno", cookies=cookies)
    assert "Comanda especial del xef" in r.body
    assert 'href="/alumno/cocina/batuts_2b"' in r.body

    r = http.get("/alumno/cocina/batuts_2b", cookies=cookies)
    assert r.status == 200
    _sin_fugas(r.body)

    r = _intentar(http, cookies, "batuts_2b", {"huecos": {"H1": 4}})
    assert "olla--perfecto" in r.body
    r = http.get("/alumno", cookies=cookies)
    assert "Comanda especial del xef" not in r.body  # l'assignació s'ha desactivat


def test_rutes_alumne_exigeixen_rol(http):
    r = http.get("/alumno")
    assert r.status == 303 and r.header("location") == "/"
    prof = _login(http, "Professor", rol="profesor")
    r = http.get("/alumno/cocina/crepes_n1", cookies=prof)
    assert r.status == 303 and r.header("location") == "/"
    alumne = _login(http, "Pau")
    r = http.get("/alumno/cocina/crepes_n2", cookies=alumne)
    assert r.status == 303 and r.header("location") == "/alumno"  # encara bloquejada
    r = http.get("/alumno/cocina/no_existeix", cookies=alumne)
    assert r.status == 303


def test_login_es_veu(http):
    r = http.get("/")
    assert r.status == 200
    for camp in ('name="usuario"', 'name="password"', 'name="class_code"', 'action="/login"', 'href="/registre"'):
        assert camp in r.body
    assert 'name="rol"' not in r.body  # el rol no es tria en entrar


def _ordre(html, patro):
    return re.findall(patro, html)


def test_maqueta_cuina(http):
    cookies = _login(http, "Ona")

    # Nivell 1: ids opacs en ordre de visualització (x1…) i programa barrejat:
    # Escalfar apareix abans que la farina, que és el primer pas de la solució.
    r = http.get("/alumno/cocina/crepes_n1", cookies=cookies)
    _sin_fugas(r.body)
    blocs = _ordre(r.body, r'class="bloc bloc--\w+ bloc--arrel" data-bloque-id="(\w+)"')
    assert blocs == ["x1", "x2", "x3", "x4", "x5", "x6"]
    paper = _ordre(r.body, r'class="paper__linia" data-bloque-id="(\w+)"')
    assert paper == ["x1", "x2", "x3", "x4", "x7", "x5", "x6"]  # x7 és el bloc fill
    assert r.body.index("Escalfar a 180 graus") < r.body.index("Afegir 1 farina")
    assert "Què necessites (sense ordre)" in r.body
    assert r.body.count('data-moure="amunt"') == 6
    # Barra de nivells: actual, i els altres bloquejats
    assert 'aria-current="page"' in r.body
    assert r.body.count("nivell--bloquejat") == 2
    assert 'id="comptador"' in r.body and 'id="veure-python"' in r.body
    assert 'id="velocitat"' in r.body

    # Encert: olla pas a pas, xef que narra, comptador, Python real i confeti (OOB)
    r = _intentar(http, cookies, "crepes_n1", {"orden": ["b1", "b2", "b3", "b4", "b5", "b6"]})
    for oob in ('id="olla"', 'id="pista"', 'id="comptador"', 'id="python-real"'):
        assert oob in r.body
    assert r.body.count('hx-swap-oob="true"') == 4
    assert "Remeno la massa (volta 2)" in r.body
    assert 'class="confeti"' in r.body
    assert "for i in range(3):" in r.body
    assert "Plat aconseguit" in r.body

    # Nivell 2: selector dins del bloc repetir; nivell 3: «Falla aquí» i etapes
    r = http.get("/alumno/cocina/crepes_n2", cookies=cookies)
    assert 'class="selector"' in r.body and r.body.count("nivell--fet") == 1
    assert 'class="forat-val" data-hueco="H1"' in r.body
    r = _intentar(http, cookies, "crepes_n2", {"huecos": {"H1": 4}})
    assert 'class="confeti"' not in r.body
    assert "Necessito una pista" in r.body and "Et queden 3 pistes" in r.body
    r = http.post(f"/api/intentos/{_intento_id(r.body)}/pista", cookies=cookies)
    assert 'id="comptador"' in r.body and ">2</button>" in r.body

    _intentar(http, cookies, "crepes_n2", {"huecos": {"H1": 3}})
    r = http.get("/alumno/cocina/crepes_n3", cookies=cookies)
    assert r.body.count("<span>Falla aquí</span>") == 8
    for etapa in ("1. Executa i observa", "2. Troba el bloc erroni", "3. Arregla"):
        assert etapa in r.body
