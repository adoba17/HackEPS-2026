"""App completa amb plantilles reals: alumne, cuina, informe i assignacions.

A diferència de test_routes_api/test_integracion_p1p2, aquí NO es mocken les
plantilles: es comprova el HTML que realment rep el navegador.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from asgi_client import ASGIClient

from backend import ai, db, seed
from backend.main import app


@pytest.fixture
def http(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(ai, "_CACHE_INFORME", {})

    async def arrancar():
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(arrancar())
    return ASGIClient(app)


def entrar(http, nombre: str, rol: str, clase: str = "3rb") -> dict[str, str]:
    return http.post(
        "/login", {"nombre": nombre, "class_code": clase, "rol": rol}
    ).cookies


def intentar(http, cookies, receta_id: str, respuesta: dict) -> object:
    return http.post("/api/intentos", {
        "receta_id": receta_id,
        "respuesta_json": json.dumps(respuesta),
        "segundos": "8",
    }, cookies=cookies)


def ultimo_intento_id() -> int:
    with db._conexion(escritura=False) as conn:
        return int(conn.execute("SELECT MAX(id) FROM intentos").fetchone()[0])


def test_login_amb_plantilla_real(http):
    response = http.get("/")
    assert response.status == 200
    assert 'name="nombre"' in response.body
    assert 'name="class_code"' in response.body
    assert 'name="rol"' in response.body
    assert "/static/htmx.min.js" in response.body
    assert "https://" not in response.body.split("<script")[0]


def test_inici_alumne_amb_comandes_reals(http):
    seed.seed_clase("3RB")
    cookies = entrar(http, "Marc", "alumno")

    response = http.get("/alumno", cookies=cookies)
    assert response.status == 200
    assert "Les comandes" in response.body
    assert "/alumno/cocina/crepes_n1" in response.body
    assert "/alumno/cocina/crepes_n2" not in response.body  # bloquejat
    assert "Comanda especial del xef" not in response.body
    assert "Entrepà" in response.body  # llibre de receptes
    # Interfície de comandes: capçalera, barra de lliçons i estrelles reals.
    assert "Lliçons i Exercicis" in response.body
    assert "Cuina Lliure (Comandes)" in response.body
    assert "★ 0/8" in response.body
    assert "1.1 Crepes clàssiques" in response.body
    assert "class=\"exercise-btn\"" in response.body


def test_cuina_publica_no_revela_la_solucio_i_el_flux_cuina(http):
    cookies = entrar(http, "Nova", "alumno")

    pagina = http.get("/alumno/cocina/crepes_n1", cookies=cookies)
    assert pagina.status == 200
    assert 'id="formulario-cuina"' in pagina.body
    assert 'id="receta"' in pagina.body
    assert 'id="olla"' in pagina.body
    assert 'id="resultado"' in pagina.body
    assert 'name="respuesta_json"' in pagina.body
    assert 'data-action="cuinar"' in pagina.body
    # Estructura del prototip lliurat, traduïda a Jinja2 sense React ni CDN.
    for clase in ("app-shell", "top-bar", "mode-switch", "roadmap-bar", "workspace-grid",
                  "panel-card", "chalkboard", "speech-bubble", "kitchen-stage",
                  "notepad-card", "col-program", "palette-box"):
        assert 'class="' + clase in pagina.body, clase
    assert "react" not in pagina.body.lower()
    assert "babel" not in pagina.body.lower()
    assert "fonts.googleapis.com" not in pagina.body
    # Espai de treball nou: enunciat, recepta pautada, programa i paleta.
    assert "La teva recepta" in pagina.body
    assert "El teu programa" in pagina.body
    assert "data-palette-tab=\"ingredients\"" in pagina.body
    assert "data-palette-bloque=" in pagina.body
    assert "data-action=\"velocidad\"" in pagina.body
    assert "data-action=\"buidar\"" in pagina.body
    assert "data-action=\"reiniciar\"" in pagina.body
    assert "data-ver-python disabled" in pagina.body  # només s'habilita en encertar
    assert 'name="segundos" value="0"' in pagina.body
    for secreto in ("reglas", "prohibidas", "pistas_fallback", "explicacion_acierto",
                    "BUCLE_DE_MENOS", "correcto", "culpable"):
        assert secreto not in pagina.body, secreto

    fallo = intentar(http, cookies, "crepes_n2", {"huecos": {"H1": 1}})
    assert fallo.status == 200
    assert "Ui! La massa té grums..." in fallo.body
    assert "Fixa't en la línia 4" in fallo.body
    assert 'class="frame' in fallo.body
    assert "Necessito una pista" in fallo.body
    assert "Què has après" not in fallo.body  # no regala la explicació

    intento_id = ultimo_intento_id()
    pista = http.post(f"/api/intentos/{intento_id}/pista", cookies=cookies)
    assert pista.status == 200
    assert "Pista 1 de 3" in pista.body
    assert "Una altra pista" in pista.body

    acierto = intentar(
        http, cookies, "crepes_n1",
        {"orden": ["b1", "b2", "b3", "b4", "b5", "b6"]},
    )
    assert acierto.status == 200
    assert "Què has après" in acierto.body
    assert "En Python real:" in acierto.body
    assert "/alumno/cocina/crepes_n2" in acierto.body  # Següent nivell


def test_depurar_no_regala_la_linia_erronia(http):
    cookies = entrar(http, "Sara", "alumno")
    response = intentar(http, cookies, "crepes_n3", {"linea": "b4s", "arreglo": "a2"})
    assert response.status == 200
    assert "Puaj! Les crepes estan salades!" in response.body
    assert "Fixa't en la línia" not in response.body
    assert 'data-linea-error=""' in response.body  # ressaltat desactivat a depurar


def test_dashboard_professor_dades_reals_i_informe(http):
    seed.seed_clase("3RB")
    cookies = entrar(http, "Professor", "profesor")

    dashboard = http.get("/profesor", cookies=cookies)
    assert dashboard.status == 200
    assert 'id="panel"' in dashboard.body
    assert 'data-tab="clase"' in dashboard.body
    assert 'data-tab="alumnos"' in dashboard.body
    assert 'data-tab="informe"' in dashboard.body
    assert "EN DIRECTE" in dashboard.body
    assert "data-cronometre" in dashboard.body
    assert "data-action=\"pausa\"" in dashboard.body
    assert "data-action=\"acabar\"" in dashboard.body

    clase = http.get("/profesor/fragmento/clase", cookies=cookies)
    assert clase.status == 200
    assert "Repeteix més vegades de les necessàries" in clase.body
    assert "Alumnes encallats" in clase.body
    assert "Marc" in clase.body
    assert "BUCLE_DE_MAS" not in clase.body  # només noms humans
    assert "Avisos" in clase.body
    assert "Què falla ara" in clase.body
    assert "Per exercici" in clase.body
    assert "Quadrícula d'alumnes" in clase.body
    assert "data-aviso-tab=\"pendents\"" in clase.body
    assert "data-action=\"vist\"" in clase.body
    assert "alumnes treballant" in clase.body
    assert "percentatge d'encert" in clase.body

    alumnos = http.get("/profesor/fragmento/alumnos", cookies=cookies)
    assert alumnos.status == 200
    assert "Alumne per alumne" in alumnos.body
    assert "Historial" in alumnos.body
    assert "Repeteix més vegades de les necessàries" in alumnos.body

    informe = http.get("/profesor/fragmento/informe", cookies=cookies)
    assert informe.status == 200
    assert "Generar informe" in informe.body
    assert "Proposta per a demà" not in informe.body

    generado = http.post("/api/profesor/informe", cookies=cookies)
    assert generado.status == 200
    assert "Com ha anat" in generado.body
    assert "Proposta per a demà" in generado.body
    assert "Acceptar" in generado.body and "Canviar" in generado.body
    assert "Descartar" in generado.body
    assert 'id="informe"' not in generado.body  # no niem #informe dins #informe


def test_acabar_llicio_informa_de_tots_els_alumnes_i_avisa_sse(http, monkeypatch):
    seed.seed_clase("3RB")
    profesor = entrar(http, "Professor", "profesor")
    eventos = []
    monkeypatch.setattr(
        "backend.routes_profesor.bus.publicar",
        lambda clase, evento, datos: eventos.append((clase, evento, datos)),
    )

    pausa = http.post("/api/profesor/llicio", {"accion": "pausa"}, cookies=profesor)
    assert pausa.status == 200
    assert "Lliçó en pausa" in pausa.body
    assert eventos[-1][1] == "estado_licion"
    assert eventos[-1][2]["estado"] == "pausada"

    final = http.post("/api/profesor/llicio", {"accion": "acabar"}, cookies=profesor)
    assert final.status == 200
    assert "Informe i pla de demà" in final.body
    assert "Què ha de millorar cada alumne" in final.body
    assert "Proposta per a demà" in final.body
    for nombre in ("Marc", "Júlia", "Sara", "Laia", "Pau"):
        assert nombre in final.body
    assert eventos[-1][1] == "estado_licion"
    assert eventos[-1][2]["estado"] == "acabada"
    assert "informe" in eventos[-1][2]["mensaje"].lower()


def test_professor_assigna_i_alumne_ho_veu_en_recarregar(http):
    seed.seed_clase("3RB")
    profesor = entrar(http, "Professor", "profesor")
    alumno = entrar(http, "Marc", "alumno")
    marc_id = int(alumno["user_id"])

    asignado = http.post("/api/profesor/asignaciones", {
        "alumno_ids": [marc_id],
        "receta_id": "batuts_2b",
        "origen": "ia_aceptada",
    }, cookies=profesor)
    assert asignado.status == 200
    assert "assignat a Marc" in asignado.body
    assert db.obtener_asignaciones_activas(marc_id)

    recargado = http.get("/alumno", cookies=alumno)
    assert "Comanda especial del xef" in recargado.body
    assert "/alumno/cocina/batuts_2b" in recargado.body
    assert "1.4 Batuts de maduixa" in recargado.body  # barra de lliçons
    cocina = http.get("/alumno/cocina/batuts_2b", cookies=alumno)
    assert cocina.status == 200
    assert "Batut" in cocina.body


def test_rols_no_es_poden_creuar(http):
    alumno = entrar(http, "Marc", "alumno", "3RB")
    profesor = entrar(http, "Professor", "profesor", "3RB")
    assert http.get("/profesor", cookies=alumno).status == 303
    assert http.get("/alumno", cookies=profesor).status == 303
    assert http.get("/profesor/fragmento/clase", cookies=alumno).status == 303
    assert http.get("/alumno/cocina/crepes_n1", cookies={}).status == 303
