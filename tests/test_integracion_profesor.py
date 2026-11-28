"""Test d'integració P4: dashboard del professor de punta a punta (SPEC §5.5, §5.6, §5.7, §6C).

Sense mocks d'estadístiques ni de plantilles: BD temporal, seed real de 3RB i IA
en pla B (sense clau d'OpenAI). Fa servir tests/asgi_client.py en lloc de
TestClient perquè httpx no és una dependència del projecte.
"""

from __future__ import annotations

import asyncio
import json
import re
from urllib.parse import parse_qsl

import pytest
from asgi_client import ASGIClient

from backend import ai, bus, db
from backend.main import app


@pytest.fixture
def entorn(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(ai, "_cliente", lambda: None)  # cap crida a la xarxa
    ai._CACHE_INFORME.clear()  # la memòria cau de 60 s és per procés
    eventos = []
    monkeypatch.setattr(bus, "publicar", lambda clase, evento, datos: eventos.append((clase, evento, datos)))

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())
    http = ASGIClient(app)
    assert json.loads(http.post("/api/seed", query="class_code=3RB").body) == {"ok": True}
    yield http, eventos
    ai._CACHE_INFORME.clear()


def _login(http, nombre, rol):
    r = http.post("/login", {"nombre": nombre, "class_code": "3RB", "rol": rol})
    assert r.status == 303
    return r.cookies


def _id(nombre):
    return db.obtener_o_crear_usuario(nombre, "alumno", "3RB")["id"]


def test_dashboard_i_pestanyes(entorn):
    http, _ = entorn
    prof = _login(http, "Professor", "profesor")
    assert prof["role"] == "profesor"

    r = http.get("/profesor", cookies=prof)
    assert r.status == 200
    assert 'id="panel"' in r.body and 'id="pestanyes"' in r.body
    assert 'data-role="profesor"' in r.body
    assert 'hx-get="/profesor/fragmento/clase"' in r.body

    # Classe: resum, conceptes amb nom humà, encallats en vermell, targetes
    r = http.get("/profesor/fragmento/clase", cookies=prof)
    assert r.status == 200
    assert "refrescar-panel from:body" in r.body
    assert "Repeteix més vegades de les necessàries" in r.body  # nom del catàleg, no el codi
    assert "BUCLE_DE_MAS" not in r.body
    assert "7 de 12 alumnes" in r.body
    assert "🚨 Marc està encallat/da" in r.body and "🚨 Júlia està encallat/da" in r.body
    assert r.body.count("al al--crit") >= 2
    assert "✅ Laia va molt bé" in r.body
    assert r.body.count('class="st st--') == 12
    assert "st st--encallat" in r.body
    assert "exemples reals" in r.body and "Ha posat «4» al forat del bucle" in r.body
    assert 'hx-swap-oob="true"' in r.body  # marca la pestanya activa

    # Alumnes: taula i historial desplegable
    r = http.get("/profesor/fragmento/alumnos", cookies=prof)
    assert r.status == 200
    assert r.body.count('class="fila-alumne"') == 12
    assert "Últims intents de Marc" in r.body
    marc = _id("Marc")
    r = http.get("/profesor/fragmento/alumnos", cookies=prof, query=f"alumno_id={marc}")
    assert re.search(rf'id="alumne-{marc}" open', r.body)

    # Informe: encara no generat
    r = http.get("/profesor/fragmento/informe", cookies=prof)
    assert r.status == 200 and "Generar informe" in r.body

    assert http.get("/profesor/fragmento/inventada", cookies=prof).status == 404


def test_informe_pla_b_i_acceptar_reforc(entorn):
    http, eventos = entorn
    prof = _login(http, "Professor", "profesor")

    r = http.post("/api/profesor/informe", cookies=prof)
    assert r.status == 200
    assert "Pla B" in r.body  # origen = fallback, sense clau d'OpenAI
    assert 'id="informe"' in r.body
    assert "Idea per a la pissarra" in r.body
    assert "Necessiten suport" in r.body and "Poden avançar" in r.body
    assert "Marc" in r.body and "Laia" in r.body
    for boto in ("Acceptar", "Canviar", "Descartar"):
        assert boto in r.body
    assert 'name="origen" value="ia_aceptada"' in r.body
    assert 'name="receta_id" value="batuts_2b"' in r.body

    # Acceptar batuts_2b per a 2 alumnes
    marc, julia = _id("Marc"), _id("Júlia")
    body = f"alumno_ids={marc}&alumno_ids={julia}&receta_id=batuts_2b&origen=ia_aceptada"
    r = _post_crudo(http, "/api/profesor/asignaciones", body, prof)
    assert r.status == 200
    assert "per a 2 alumnes" in r.body and "Marc" in r.body

    clase, evento, datos = eventos[-1]
    assert (clase, evento) == ("3RB", "nueva_asignacion")
    assert sorted(datos["alumno_ids"]) == sorted([marc, julia])
    assert datos["receta_id"] == "batuts_2b" and datos["titulo"] == "Batuts"
    assert [a["receta_id"] for a in db.obtener_asignaciones_activas(marc)] == ["batuts_2b"]

    # Tornar a acceptar no duplica l'assignació
    _post_crudo(http, "/api/profesor/asignaciones", body, prof)
    assert len(db.obtener_asignaciones_activas(marc)) == 1

    # L'alumne veu la Comanda especial del xef
    alumno = _login(http, "Marc", "alumno")
    r = http.get("/alumno", cookies=alumno)
    assert "Comanda especial del xef" in r.body
    assert 'href="/alumno/cocina/batuts_2b"' in r.body
    # Un alumne no assignat, no
    r = http.get("/alumno", cookies=_login(http, "Pol", "alumno"))
    assert "Comanda especial del xef" not in r.body


def test_canviar_assigna_amb_origen_profesor_i_valida(entorn):
    http, eventos = entorn
    prof = _login(http, "Professor", "profesor")
    sara = _id("Sara")
    r = _post_crudo(http, "/api/profesor/asignaciones", f"alumno_ids={sara}&alumno_ids=9999&receta_id=crepes_n1&origen=profesor", prof)
    assert r.status == 200 and "per a 1 alumne" in r.body
    assert eventos[-1][2]["alumno_ids"] == [sara]  # l'id de fora de la classe es descarta
    assert db.obtener_asignaciones_activas(sara)[0]["receta_id"] == "crepes_n1"

    assert _post_crudo(http, "/api/profesor/asignaciones", "receta_id=inventada&origen=profesor", prof).status == 422
    assert _post_crudo(http, "/api/profesor/asignaciones", "receta_id=batuts_2b&origen=ia", prof).status == 422


def test_rutes_professor_exigeixen_rol(entorn):
    http, _ = entorn
    alumno = _login(http, "Marc", "alumno")
    r = http.get("/profesor", cookies=alumno)
    assert r.status == 303 and r.header("location") == "/"
    assert http.get("/profesor/fragmento/clase").status == 303
    assert http.post("/api/profesor/informe", cookies=alumno).status == 403
    assert _post_crudo(http, "/api/profesor/asignaciones", "receta_id=batuts_2b&origen=profesor", alumno).status == 403


def _post_crudo(http, path, body, cookies):
    """POST amb camps repetits (alumno_ids): urlencode accepta una llista de parelles."""
    return http.post(path, parse_qsl(body), cookies=cookies)


def _filas(sql, params=()):
    with db._conexion(escritura=False) as conn:
        return conn.execute(sql, params).fetchall()


def test_alumne_nou_apareix_al_dashboard(entorn):
    http, eventos = entorn
    # Alumne que no és del seed, amb el codi en minúscules i espais
    r = http.post("/login", {"nombre": "Zoe", "class_code": " 3rb ", "rol": "alumno"})
    zoe = r.cookies
    assert zoe["class_code"] == "3RB"  # normalitzat a majúscules
    # Professor que entra amb el codi escrit d'una altra manera
    prof = http.post("/login", {"nombre": "Professor", "class_code": "3Rb", "rol": "profesor"}).cookies
    assert prof["class_code"] == "3RB"

    # Zoe cuina crepes_n1 amb un error (escalfa abans de res)
    r = http.post("/api/intentos", {
        "receta_id": "crepes_n1",
        "respuesta_json": json.dumps({"orden": ["b5", "b1", "b2", "b3", "b4", "b6"]}),
        "segundos": "30",
    }, cookies=zoe)
    assert r.status == 200 and "olla--crudo" in r.body

    # L'event SSE surt amb el mateix class_code que escolta el professor
    clase, evento, datos = eventos[-1]
    assert (clase, evento) == ("3RB", "nuevo_intento")
    assert datos["nombre"] == "Zoe" and datos["concepto_erroneo"] == "ORDEN_SECUENCIA"
    assert db.normalizar_class_code(prof["class_code"]) == clase

    # El professor veu el nom i l'error a panel_clase (comptat com a intent d'avui)
    r = http.get("/profesor/fragmento/clase", cookies=prof)
    assert "Zoe" in r.body
    assert "No té clar que l&#39;ordre dels passos importa" in r.body or "No té clar que l'ordre dels passos importa" in r.body
    assert re.search(r'plat--crudo"><span aria-hidden="true">[^<]*</span><b>1</b>', r.body)
    # I a la pestanya Alumnes, amb la seva resposta explicada
    r = http.get("/profesor/fragmento/alumnos", cookies=prof)
    assert "Últims intents de Zoe" in r.body and "Ordre: Escalfar a 180 graus" in r.body


def test_logout_esborra_cookies(entorn):
    http, _ = entorn
    for nombre, rol, pagina in (("Marc", "alumno", "/alumno"), ("Professor", "profesor", "/profesor")):
        cookies = _login(http, nombre, rol)
        r = http.get(pagina, cookies=cookies)
        assert 'href="/logout"' in r.body and "Sortir" in r.body

        r = http.get("/logout", cookies=cookies)
        assert r.status == 303 and r.header("location") == "/"
        esborrades = [v for k, v in r.headers if k.lower() == "set-cookie"]
        for nom in ("user_id", "nombre", "role", "class_code"):
            assert any(c.startswith(f"{nom}=") and ("Max-Age=0" in c or "expires=" in c.lower()) for c in esborrades), nom

    # Sense cookies es torna a veure el login
    assert 'action="/login"' in http.get("/").body


def test_buidar_dades_de_la_classe(entorn):
    http, eventos = entorn
    prof = _login(http, "Professor", "profesor")
    # Dades d'una altra classe que NO s'han d'esborrar
    altre = db.obtener_o_crear_usuario("Iu", "alumno", "4ESO")
    db.guardar_intento(altre["id"], "crepes_n2", 2, '{"huecos": {"H1": 4}}', False, "aguado", "BUCLE_DE_MAS", "b4")
    # Una pista i una assignació a 3RB
    marc = _id("Marc")
    intento = _filas("SELECT id FROM intentos WHERE alumno_id = ?", (marc,))[0]["id"]
    db.guardar_pista(intento, 1, "Pista de prova", "fallback")
    db.crear_asignacion(marc, "batuts_2b", "profesor")

    r = http.get("/profesor", cookies=prof)
    assert "Buidar dades de la classe" in r.body and "hx-confirm=" in r.body  # demana confirmació

    assert http.post("/api/profesor/buidar", cookies=_login(http, "Marc", "alumno")).status == 403

    abans = http.post("/api/profesor/informe", cookies=prof).body  # queda 60 s a la memòria cau
    assert "Marc" in abans.split('id="informe"')[1].split("Proposta de reforç")[0]

    r = http.post("/api/profesor/buidar", cookies=prof)
    assert r.status == 200 and "Classe 3RB buidada" in r.body
    assert "Encara cap error" in r.body
    clase = "SELECT {} FROM {} t JOIN usuarios u ON u.id = t.alumno_id WHERE u.class_code = ?"
    assert _filas(clase.format("COUNT(*) n", "intentos"), ("3RB",))[0]["n"] == 0
    assert _filas(clase.format("COUNT(*) n", "asignaciones"), ("3RB",))[0]["n"] == 0
    assert _filas("SELECT COUNT(*) n FROM pistas")[0]["n"] == 0
    assert _filas(clase.format("COUNT(*) n", "intentos"), ("4ESO",))[0]["n"] == 1  # l'altra classe, intacta
    assert "Comanda especial del xef" not in http.get("/alumno", cookies=_login(http, "Marc", "alumno")).body

    # L'informe no reaprofita dades velles de la memòria cau
    r = http.post("/api/profesor/informe", cookies=prof)
    assert "Marc" not in r.body.split('id="informe"')[1].split("Proposta de reforç")[0]

    # La demo es pot tornar a carregar, però només si es demana
    r = http.post("/api/profesor/demo", cookies=prof)
    assert "Dades de demostració carregades" in r.body
    assert "🚨 Marc està encallat/da" in r.body
