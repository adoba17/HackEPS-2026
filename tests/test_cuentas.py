"""Tests d'integració (SPEC §5.9): comptes, lliçons del dia, lliçons noves de punta a punta,
resum de final de classe, classes adaptades (IA amb pla B), tutorial i veu.

BD temporal, motor real, IA desactivada (o substituïda) i bus capturat.
"""

from __future__ import annotations

import asyncio
import json
import re
from types import SimpleNamespace
from urllib.parse import parse_qsl

import pytest
from asgi_client import ASGIClient

from backend import adaptadas, ai, bus, cuentas, db, routes_extra
from backend.ids_publicos import mapa_ids, visible
from backend.main import app
from core import motor

PROHIBIDES_HTML = ("reglas", "prohibidas", "correcto", "programa_corregido", "linea_erronea",
                   "pistas_fallback", "concepto_erroneo", "_solucion", "concepto_linea", '"espera"')


@pytest.fixture
def entorn(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    monkeypatch.delenv("CUINA_LOGIN_DEMO", raising=False)  # només comptes
    monkeypatch.setattr(ai, "_cliente", lambda: None)
    ai._CACHE_INFORME.clear()
    eventos = []
    monkeypatch.setattr(bus, "publicar", lambda c, e, d: eventos.append((c, e, d)))

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())
    yield SimpleNamespace(http=ASGIClient(app), eventos=eventos)
    ai._CACHE_INFORME.clear()


def _registre(http, nombre, usuario, rol, password="secret1", class_code=""):
    return http.post("/registre", {"nombre": nombre, "usuario": usuario, "password": password,
                                   "password2": password, "rol": rol, "class_code": class_code})


def _login(http, usuario, password="secret1", class_code=""):
    return http.post("/login", {"usuario": usuario, "password": password, "class_code": class_code})


def _post(http, path, body, cookies):
    return http.post(path, parse_qsl(body), cookies=cookies)


def _cuinar(http, cookies, receta_id, respuesta):
    r = http.post("/api/intentos", {"receta_id": receta_id, "respuesta_json": json.dumps(respuesta),
                                    "segundos": "9"}, cookies=cookies)
    assert r.status == 200, r.body
    return r


def _sense_fugues(html):
    for paraula in PROHIBIDES_HTML:
        assert paraula not in html, f"fuga: {paraula}"


def _classe_amb_llicons(env, lecciones, iniciar=True):
    prof = _registre(env.http, "Anna", "anna.prof", "profesor").cookies
    body = "nombre=3r ESO B&" + "&".join(f"lecciones={l}" for l in lecciones)
    r = _post(env.http, "/profesor/clases", body, prof)
    assert r.status == 303
    codigo = r.cookies["class_code"]
    prof = {**prof, "class_code": codigo}
    if iniciar:
        env.http.post(f"/profesor/clases/{codigo}/estado", {"estado": "activa"}, cookies=prof)
    return prof, codigo


# --- Comptes -------------------------------------------------------------------------

def test_comptes_registre_login_i_rol(entorn):
    http = entorn.http
    # L'entrada antiga (nom + rol) ja no funciona sense mode demo
    r = http.post("/login", {"nombre": "Marc", "class_code": "3RB", "rol": "profesor"})
    assert r.status == 400 and "Usuari o contrasenya incorrectes" in r.body
    assert 'name="rol"' not in http.get("/").body

    r = _registre(http, "Anna", "anna.prof", "profesor")
    assert r.status == 303 and r.header("location") == "/profesor"
    prof = r.cookies
    assert prof["role"] == "profesor" and "cuenta_id" in prof
    assert http.get("/profesor", cookies=prof).header("location") == "/profesor/clases"

    # Errors de registre
    assert "ja existeix" in _registre(http, "Altra", "anna.prof", "alumno").body
    r = http.post("/registre", {"nombre": "X", "usuario": "xavi", "password": "abcd", "password2": "abce", "rol": "alumno"})
    assert r.status == 400 and "no coincideixen" in r.body
    assert _registre(http, "X", "amb espai", "alumno").status == 400
    assert _registre(http, "X", "curt", "alumno", password="12").status == 400

    # Alumne sense classe: va a /unir
    r = _registre(http, "Laia", "laia", "alumno")
    assert r.status == 303 and r.header("location") == "/unir"
    laia = r.cookies
    assert "Uneix-te a una classe" in http.get("/unir", cookies=laia).body
    assert http.post("/unir", {"class_code": "ZZZZ"}, cookies=laia).status == 400

    codigo = _post(http, "/profesor/clases", "nombre=Prova&lecciones=seq_entrepa", prof).cookies["class_code"]
    r = http.post("/unir", {"class_code": codigo.lower()}, cookies=laia)
    assert r.status == 303 and r.header("location") == "/alumno"
    assert r.cookies["class_code"] == codigo

    # Contrasenya equivocada; i, sense codi, torna a la seva última classe
    assert _login(http, "laia", "dolenta").status == 400
    r = _login(http, "LAIA")
    assert r.status == 303 and r.cookies["class_code"] == codigo and r.cookies["role"] == "alumno"
    assert any(e == "alumno_unido" for _, e, _ in entorn.eventos)

    # El rol és el del compte: el professor entra com a professor
    assert _login(http, "anna.prof").cookies["role"] == "profesor"


def test_comptes_en_bloc_i_comptes_del_seed(entorn):
    http = entorn.http
    prof, codigo = _classe_amb_llicons(entorn, ["bucles_crepes"])
    r = http.post("/api/profesor/comptes", {"noms": "Laia Puig\nPau\n\nLaia Puig"}, cookies=prof)
    files = re.findall(r"<td>([^<]+)</td><td><code>([^<]+)</code></td><td><code>([^<]+)</code></td>", r.body)
    assert len(files) == 2 and "no es tornaran a mostrar" in r.body
    nom, usuari, contrasenya = files[0]
    assert nom == "Laia Puig" and usuari.startswith("laiapuig")
    r = _login(http, usuari, contrasenya)
    assert r.status == 303 and r.cookies["class_code"] == codigo

    # Comptes de demostració del seed (contrasenya «cuina»)
    http.post("/api/seed", query="class_code=3RB")
    r = _login(http, "marc", "cuina")
    assert r.status == 303 and r.cookies["class_code"] == "3RB"
    assert "Comandes d&#39;avui" in http.get("/alumno", cookies=r.cookies).body or "Comandes d'avui" in http.get("/alumno", cookies=r.cookies).body
    assert _login(http, "professor", "cuina").header("location") == "/profesor"


# --- Lliçons del dia i lliçons noves de punta a punta ------------------------------------

CORRECTES = {
    "entrepa_n1": {"orden": ["b1", "b2", "b3", "b4", "b5", "b6"]},
    "entrepa_n2": {"encaixar": {"H1": "p1", "H2": "p2", "H3": "p3"}},
    "esmorzar_n1": {"huecos": {"H1": "maduixa", "H2": "xocolata"}},
    "esmorzar_n2": {"encaixar": {"H1": "p1", "H2": "p2", "H3": "p3"}},
    "esmorzar_n3": {"linea": "f1c", "arreglo": "a1"},
    "pasta_n1": {"huecos": {"H1": "formatge"}},
    "pasta_n2": {"linea": "b3", "arreglo": "a1"},
}


def test_professor_tria_llicons_i_tots_les_fan(entorn):
    http = entorn.http
    prof, codigo = _classe_amb_llicons(entorn, ["seq_entrepa", "funcions_esmorzar", "condicions_pasta"], iniciar=False)
    assert db.lecciones_de_clase(codigo) == ["seq_entrepa", "funcions_esmorzar", "condicions_pasta"]
    dash = http.get("/profesor", cookies=prof).body
    assert "Seqüència: l&#39;entrepà" in dash or "Seqüència: l'entrepà" in dash
    assert 'name="lecciones" value="funcions_esmorzar" checked' in dash

    alumne = _registre(http, "Pol", "pol", "alumno", class_code=codigo).cookies
    assert "Esperant que el professor comenci" in http.get("/alumno", cookies=alumne).body
    http.post(f"/profesor/clases/{codigo}/estado", {"estado": "activa"}, cookies=prof)

    inici = http.get("/alumno", cookies=alumne).body
    assert "Funcions amb paràmetres" in inici and "Condicions: pasta a la carta" in inici
    assert 'href="/alumno/cocina/entrepa_n1"' in inici and 'href="/alumno/cocina/esmorzar_n1"' in inici
    assert 'href="/alumno/cocina/esmorzar_n2"' not in inici  # bloquejat fins encertar el nivell 1
    assert 'href="/alumno/cocina/crepes_n1"' not in inici  # bucles no és del dia
    assert "Properament" in inici  # la lliçó de bucles surt al llibre de receptes
    assert http.get("/alumno/cocina/crepes_n1", cookies=alumne).status == 303

    for receta_id, respuesta in CORRECTES.items():
        r = http.get(f"/alumno/cocina/{receta_id}", cookies=alumne)
        assert r.status == 200, receta_id
        _sense_fugues(r.body)
        # La resposta es fa amb els ids opacs que aquest alumne veu a la pantalla.
        mapa = mapa_ids(motor.obtener_receta(receta_id), int(alumne["user_id"]))
        r = _cuinar(http, alumne, receta_id, visible(respuesta, mapa))
        assert "olla--perfecto" in r.body, receta_id
        seguent = motor.siguiente_receta(receta_id)
        if seguent:
            assert f'href="/alumno/cocina/{seguent}"' in r.body
        else:
            assert "Tornar a les comandes" in r.body

    # Canviar les lliçons avisa els alumnes connectats
    r = _post(http, f"/profesor/clases/{codigo}/lecciones", "lecciones=bucles_crepes", prof)
    assert r.status == 303 and db.lecciones_de_clase(codigo) == ["bucles_crepes"]
    assert entorn.eventos[-1][:2] == (codigo, "lecciones_cambiadas")
    assert _post(http, f"/profesor/clases/{codigo}/lecciones", "lecciones=inventada", prof).status == 422


def test_cuina_dels_tipus_nous(entorn):
    http = entorn.http
    prof, codigo = _classe_amb_llicons(entorn, ["seq_entrepa", "funcions_esmorzar", "condicions_pasta"])
    alumne = _registre(http, "Pol", "pol", "alumno", class_code=codigo).cookies
    _cuinar(http, alumne, "entrepa_n1", CORRECTES["entrepa_n1"])
    _cuinar(http, alumne, "esmorzar_n1", CORRECTES["esmorzar_n1"])

    # Arrossegar: forats, paleta de blocs i blocs amb draggable
    r = http.get("/alumno/cocina/entrepa_n2", cookies=alumne).body
    assert r.count('class="bloc bloc--forat forat-drop') == 3
    assert 'id="peces"' in r and r.count('draggable="true"') == 5
    assert 'data-tipo="encaixar"' in r and "Arrossega" in r
    # Funcions: definició i crides en Python
    r = http.get("/alumno/cocina/esmorzar_n2", cookies=alumne).body
    assert "def fer_crepe(farcit, per):" in r and 'data-py="fer_crepe(&#34;maduixa&#34;, &#34;Aina&#34;)"' in r
    r = http.get("/alumno/cocina/esmorzar_n1", cookies=alumne).body
    assert 'name="hueco-H1" value="maduixa"' in r and 'name="hueco-H2" value="xocolata"' in r
    # Condicions: branca «si no» i clients
    r = http.get("/alumno/cocina/pasta_n1", cookies=alumne).body
    assert "bloc__dins--sino" in r and "Anna vol formatge" in r and "for client in clients:" in r

    # Error de condició: plat equivocat, el xef explica per a quin client
    r = _cuinar(http, alumne, "pasta_n1", {"huecos": {"H1": "tomaquet"}})
    assert "olla--equivocado" in r.body and "Per a Anna:" in r.body and "Plat equivocat" in r.body
    # Arrossegar amb error
    r = _cuinar(http, alumne, "entrepa_n2", {"encaixar": {"H1": "p5", "H2": "p2", "H3": "p3"}})
    assert "olla--equivocado" in r.body and '[data-bloque-id="y4"] > .pas' in r.body
    # Respostes invàlides
    r = http.post("/api/intentos", {"receta_id": "entrepa_n2", "segundos": "1",
                                    "respuesta_json": json.dumps({"encaixar": {"H1": "p1"}})}, cookies=alumne)
    assert r.status == 422
    r = http.post("/api/intentos", {"receta_id": "no_existeix", "segundos": "1", "respuesta_json": "{}"}, cookies=alumne)
    assert r.status == 404


# --- Resum de final de classe i classes adaptades -----------------------------------------

def _prof_3rb(env):
    env.http.post("/api/seed", query="class_code=3RB")
    return _login(env.http, "professor", "cuina").cookies


def test_resum_de_final_de_classe_pla_b(entorn):
    http = entorn.http
    prof = _prof_3rb(entorn)
    http.post("/profesor/clases/3RB/estado", {"estado": "cerrada"}, cookies=prof)
    dash = http.get("/profesor", cookies=prof).body
    assert 'hx-get="/profesor/fragmento/resum"' in dash and "La classe ha acabat" in dash

    r = http.get("/profesor/fragmento/resum", cookies=prof)
    assert 'hx-post="/api/profesor/resum" hx-trigger="load"' in r.body  # es genera sol

    r = http.post("/api/profesor/resum", cookies=prof)
    assert r.status == 200
    assert "Pla B" in r.body and "On s&#39;ha fallat més" in r.body or "On s'ha fallat més" in r.body
    assert "Repeteix més vegades de les necessàries" in r.body
    assert "Marc" in r.body and "encallat/da" in r.body
    assert "Crear la classe següent amb aquestes lliçons" in r.body
    assert r.body.count('<article class="resum-alumne') == 12
    # Es desa: la pestanya el mostra sense tornar-lo a generar
    assert "Pla B" in http.get("/profesor/fragmento/resum", cookies=prof).body

    # «Crear la classe següent» crea una classe nova amb les lliçons recomanades
    seguents = re.findall(r'name="lecciones" value="([a-z_]+)"', r.body)
    assert seguents
    body = "nombre=Seg&" + "&".join(f"lecciones={l}" for l in seguents)
    codigo = _post(http, "/profesor/clases", body, prof).cookies["class_code"]
    assert db.lecciones_de_clase(codigo) == seguents


def test_classe_adaptada_proposta_revisio_i_alumne(entorn):
    http = entorn.http
    prof = _prof_3rb(entorn)
    marc_id = db.obtener_o_crear_usuario("Marc", "alumno", "3RB")["id"]

    r = _post(http, "/api/profesor/adaptada", f"alumno_id={marc_id}", prof)
    assert r.status == 200 and "Pendent de revisar" in r.body and "Pla B" in r.body
    proposta = adaptadas.de_clase("3RB")[0]
    receptes = proposta["datos"]["receptes"]
    assert len(receptes) == 3 and proposta["estado"] == "propuesta"
    assert all(r_["id"].startswith(f"adapt{proposta['id']}_") for r_ in receptes)
    assert proposta["datos"]["concepto"] == "BUCLE_DE_MAS"
    assert "Solució:" in r.body and "Acceptar i enviar-la" in r.body

    marc = _login(http, "marc", "cuina").cookies
    assert "Comanda especial del xef" not in http.get("/alumno", cookies=marc).body  # encara no acceptada
    assert http.get(f"/alumno/cocina/{receptes[0]['id']}", cookies=marc).status == 303

    r = http.post(f"/api/profesor/adaptada/{proposta['id']}/acceptar", cookies=prof)
    assert "Acceptada" in r.body
    assert entorn.eventos[-1][1] == "nueva_asignacion" and entorn.eventos[-1][2]["alumno_ids"] == [marc_id]
    inici = http.get("/alumno", cookies=marc).body
    assert inici.count("Comanda especial del xef") == 3
    r = http.get(f"/alumno/cocina/{receptes[0]['id']}", cookies=marc)
    assert r.status == 200
    _sense_fugues(r.body)
    r = _cuinar(http, marc, receptes[0]["id"], receptes[0]["_solucion"])
    assert "olla--perfecto" in r.body
    assert http.get("/alumno", cookies=marc).body.count("Comanda especial del xef") == 2

    # Segueix el compte: a una classe nova, l'alumne encara té les que li queden
    prof_b = _registre(http, "Bea", "bea.prof", "profesor").cookies
    nova = _post(http, "/profesor/clases", "nombre=Nova&lecciones=seq_entrepa", prof_b).cookies["class_code"]
    http.post(f"/profesor/clases/{nova}/estado", {"estado": "activa"}, cookies={**prof_b, "class_code": nova})
    marc_nova = _login(http, "marc", "cuina", nova).cookies
    assert http.get("/alumno", cookies=marc_nova).body.count("Comanda especial del xef") == 2

    # Tornar a generar i descartar
    r = http.post(f"/api/profesor/adaptada/{proposta['id']}/regenerar", cookies=prof)
    assert adaptadas.obtener(proposta["id"])["estado"] == "descartada"
    nova_proposta = adaptadas.de_clase("3RB")[0]
    assert nova_proposta["id"] != proposta["id"] and nova_proposta["estado"] == "propuesta"
    http.post(f"/api/profesor/adaptada/{nova_proposta['id']}/descartar", cookies=prof)
    assert adaptadas.obtener(nova_proposta["id"])["estado"] == "descartada"
    assert http.post("/api/profesor/adaptada/9999/acceptar", cookies=prof).status == 404
    assert _post(http, "/api/profesor/adaptada", "alumno_id=9999", prof).status == 404


def test_classe_adaptada_amb_ia_valida_el_que_proposa(entorn, monkeypatch):
    http = entorn.http
    prof = _prof_3rb(entorn)
    sara_id = db.obtener_o_crear_usuario("Sara", "alumno", "3RB")["id"]
    monkeypatch.setattr(ai, "_cliente", lambda: object())
    monkeypatch.setattr(ai, "_json_ia", lambda cliente, sistema, usuario: {
        "titol": "Bucles per a la Sara", "motiu": "Practicar què va dins i fora del bucle.",
        "receptes": [
            {"plantilla": "bucle_completar", "tema": "sopa", "veces": 3},
            {"plantilla": "inventada", "tema": "x"},                      # no existeix -> pla B
            {"plantilla": "funcio_completar", "tema": "entrepa", "farcits": ["formatge", "pernil"],
             "noms": ["Nil", "Hacker"]},                                   # nom no permès -> es corregeix
        ],
    })
    _post(http, "/api/profesor/adaptada", f"alumno_id={sara_id}", prof)
    proposta = adaptadas.de_clase("3RB")[0]
    assert proposta["origen"] == "ia" and proposta["datos"]["titol"] == "Bucles per a la Sara"
    receptes = proposta["datos"]["receptes"]
    assert len(receptes) == 3
    assert receptes[0]["titulo"].startswith("Sopa") and receptes[0]["_solucion"] == {"huecos": {"H1": 3}}
    assert receptes[2]["concepto"] == "funcions" and "Hacker" not in json.dumps(receptes[2])
    for receta in receptes:  # totes es poden resoldre i la solució no arriba a l'alumne
        sense = {k: v for k, v in receta.items() if k != "_solucion"}
        assert motor.ejecutar(sense, receta["_solucion"])["ok"]
        assert "_solucion" not in motor.obtener_receta(receta["id"])


def test_resum_amb_ia_no_accepta_alumnes_inventats(entorn, monkeypatch):
    prof = _prof_3rb(entorn)
    monkeypatch.setattr(ai, "_cliente", lambda: object())
    monkeypatch.setattr(ai, "_json_ia", lambda c, s, u: {
        "general": {"resum": "Classe molt treballada.", "recomanacions": ["Repassar els bucles."]},
        "alumnos": [{"nombre": "Marc", "resum": "En Marc s'esforça."}, {"nombre": "Intrús", "resum": "No existeix."}],
    })
    r = entorn.http.post("/api/profesor/resum", cookies=prof)
    assert "Redactat per la IA" in r.body and "Classe molt treballada." in r.body
    assert "En Marc s&#39;esforça." in r.body or "En Marc s'esforça." in r.body
    assert "Intrús" not in r.body


# --- Tutorial i veu -----------------------------------------------------------------------

def test_tutorial_primeres_vegades(entorn):
    http = entorn.http
    prof, codigo = _classe_amb_llicons(entorn, ["bucles_crepes"])
    assert 'id="tutorial"' in http.get("/profesor", cookies=prof).body
    http.post("/api/tutorial/profesor_dashboard", cookies=prof)
    assert 'id="tutorial"' not in http.get("/profesor", cookies=prof).body

    alumne = _registre(http, "Pol", "pol", "alumno", class_code=codigo).cookies
    r = http.get("/alumno", cookies=alumne).body
    assert 'id="tutorial"' in r and "Benvingut a la Cuina de Codi" in r
    assert http.post("/api/tutorial/alumno_inicio", cookies=alumne).status == 200
    assert 'id="tutorial"' not in http.get("/alumno", cookies=alumne).body
    assert 'id="tutorial"' in http.get("/alumno", cookies=alumne, query="tutorial=1").body  # es pot tornar a veure
    assert 'id="tutorial"' in http.get("/alumno/cocina/crepes_n1", cookies=alumne).body  # el de la cuina és un altre
    assert http.post("/api/tutorial/inventat", cookies=alumne).status == 404


def test_veu_del_xef(entorn, monkeypatch):
    http = entorn.http
    prof, codigo = _classe_amb_llicons(entorn, ["bucles_crepes"])
    assert http.get("/api/veu", query="text=Hola").status == 403
    assert http.get("/api/veu", cookies=prof, query="text=Hola").status == 204  # sense clau: veu del navegador
    crides = []
    monkeypatch.setenv("ELEVENLABS_API_KEY", "prova")
    monkeypatch.setattr(routes_extra, "_elevenlabs", lambda text: crides.append(text) or b"ID3audio")
    routes_extra._CACHE.clear()
    r = http.get("/api/veu", cookies=prof, query="text=Remeno%20la%20massa")
    assert r.status == 200 and r.header("content-type") == "audio/mpeg" and r.body == "ID3audio"
    http.get("/api/veu", cookies=prof, query="text=Remeno%20la%20massa")
    assert crides == ["Remeno la massa"]  # la segona surt de la memòria cau
    assert 'data-veu' in http.get(f"/alumno/cocina/crepes_n1",
                                  cookies=_registre(http, "Pol", "pol", "alumno", class_code=codigo).cookies).body
