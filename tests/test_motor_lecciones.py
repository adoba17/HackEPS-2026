"""Tests del motor per a les lliçons v2.1 (SPEC §5.9): seqüència, funcions, condicions i encaixar."""

from __future__ import annotations

import json

import pytest

from backend import ai
from core.motor import (aplanar, cargar_catalogo, cargar_lecciones, ejecutar, leccion_de_receta,
                        obtener_leccion, obtener_receta, receta_publica, siguiente_receta)

NUEVAS = [r["id"] for r in cargar_lecciones()["recetas"]]


def _run(receta_id, respuesta):
    return ejecutar(obtener_receta(receta_id), respuesta)


CASOS = [
    # (recepta, resposta, ok, resultado, concepto, linea_error)
    ("entrepa_n1", {"orden": ["b1", "b2", "b3", "b4", "b5", "b6"]}, True, "perfecto", None, None),
    ("entrepa_n1", {"orden": ["b1", "b3", "b2", "b4", "b5", "b6"]}, True, "perfecto", None, None),
    ("entrepa_n1", {"orden": ["b2", "b1", "b3", "b4", "b5", "b6"]}, False, "equivocado", "ORDEN_SECUENCIA", "b2"),
    ("entrepa_n1", {"orden": ["b1", "b2", "b3", "b5", "b4", "b6"]}, False, "incompleto", "ORDEN_SECUENCIA", "b5"),
    ("entrepa_n1", {"orden": ["b1", "b4", "b2", "b3", "b5", "b6"]}, False, "equivocado", "ORDEN_SECUENCIA", "b2"),
    ("entrepa_n2", {"encaixar": {"H1": "p1", "H2": "p2", "H3": "p3"}}, True, "perfecto", None, None),
    ("entrepa_n2", {"encaixar": {"H1": "p2", "H2": "p1", "H3": "p3"}}, False, "equivocado", "ORDEN_SECUENCIA", "p1"),
    ("entrepa_n2", {"encaixar": {"H1": "p1", "H2": "p2", "H3": "p4"}}, False, "incompleto", "PASO_OLVIDADO", None),
    ("entrepa_n2", {"encaixar": {"H1": "p3", "H2": "p1", "H3": "p2"}}, False, "incompleto", "ORDEN_SECUENCIA", "p3"),
    ("entrepa_n2", {"encaixar": {"H1": "p5", "H2": "p2", "H3": "p3"}}, False, "equivocado", "DESPISTE", "p5"),
    ("esmorzar_n1", {"huecos": {"H1": "maduixa", "H2": "xocolata"}}, True, "perfecto", None, None),
    ("esmorzar_n1", {"huecos": {"H1": "xocolata", "H2": "maduixa"}}, False, "equivocado", "PARAMETRO_EQUIVOCADO", "b1"),
    ("esmorzar_n1", {"huecos": {"H1": "maduixa", "H2": "sucre"}}, False, "equivocado", "PARAMETRO_EQUIVOCADO", "b2"),
    ("esmorzar_n2", {"encaixar": {"H1": "p3", "H2": "p1", "H3": "p2"}}, True, "perfecto", None, None),
    ("esmorzar_n2", {"encaixar": {"H1": "p4", "H2": "p2", "H3": "p3"}}, False, "incompleto", "FUNCION_NO_REUTILIZADA", "f1"),
    ("esmorzar_n2", {"encaixar": {"H1": "p5", "H2": "p2", "H3": "p3"}}, False, "equivocado", "PARAMETRO_EQUIVOCADO", "f1"),
    ("esmorzar_n3", {"linea": "f1c", "arreglo": "a1"}, True, "perfecto", None, None),
    ("esmorzar_n3", {"linea": "f1c", "arreglo": "a2"}, False, "equivocado", "FUNCION_NO_REUTILIZADA", "f1c"),
    ("esmorzar_n3", {"linea": "b2", "arreglo": "a1"}, False, "equivocado", "VALOR_FIJO_EN_FUNCION", "f1c"),
    ("pasta_n1", {"huecos": {"H1": "formatge"}}, True, "perfecto", None, None),
    ("pasta_n1", {"huecos": {"H1": "tomaquet"}}, False, "equivocado", "CONDICION_INVERTIDA", "b3"),
    ("pasta_n1", {"huecos": {"H1": "pasta"}}, False, "equivocado", "CONDICION_INVERTIDA", "b3"),
    ("pasta_n2", {"linea": "b3", "arreglo": "a1"}, True, "perfecto", None, None),
    ("pasta_n2", {"linea": "b3", "arreglo": "a2"}, False, "equivocado", "CONDICION_INVERTIDA", "b3"),
    ("pasta_n2", {"linea": "b1"}, False, "equivocado", "CONDICION_INVERTIDA", "b3"),
]


@pytest.mark.parametrize("receta_id,respuesta,ok,resultado,concepto,linea", CASOS,
                         ids=[f"{c[0]}-{i}" for i, c in enumerate(CASOS)])
def test_casos_lliçons(receta_id, respuesta, ok, resultado, concepto, linea):
    out = _run(receta_id, respuesta)
    assert out["ok"] is ok
    assert out["resultado"] == resultado
    assert out["concepto_erroneo"] == concepto
    assert out["linea_error"] == linea
    assert out["mensaje"], "cada resultat ha de tenir missatge"
    if out["frames"]:
        assert out["frames"][-1]["olla"] == resultado
    assert (out["explicacion_acierto"] is not None) is ok


def test_funcio_substitueix_parametres_als_textos():
    out = _run("esmorzar_n1", {"huecos": {"H1": "maduixa", "H2": "xocolata"}})
    textos = [f["texto"] for f in out["frames"]]
    assert "Afegir-hi maduixa" in textos and "Afegir-hi xocolata" in textos
    assert "Emplatar la crepe de xocolata per a Pau" in textos
    assert out["frames"][-1]["estado"]["platos"] == {"Laia:crepe_maduixa": 1, "Pau:crepe_xocolata": 1}
    assert "@farcit" not in out["frames"][0]["estado"]["ing"]


def test_condicio_cuina_per_a_cada_client():
    out = _run("pasta_n1", {"huecos": {"H1": "formatge"}})
    clients = [f["cliente"] for f in out["frames"]]
    assert clients[0] == "Anna" and clients[-1] == "Pau"
    textos_anna = [f["texto"] for f in out["frames"] if f["cliente"] == "Anna"]
    textos_pau = [f["texto"] for f in out["frames"] if f["cliente"] == "Pau"]
    assert "Afegir formatge ratllat" in textos_anna and "Afegir salsa de tomàquet" in textos_pau
    # Si falla el primer client, ja no es cuina per al segon
    malament = _run("pasta_n1", {"huecos": {"H1": "tomaquet"}})
    assert {f["cliente"] for f in malament["frames"]} == {"Anna"}


def test_les_receptes_antigues_mantenen_la_forma_de_sortida():
    out = _run("crepes_n2", {"huecos": {"H1": 3}})
    assert all("cliente" not in f and "platos" not in f["estado"] for f in out["frames"])


@pytest.mark.parametrize("respuesta", [
    {"encaixar": {"H1": "p1", "H2": "p1", "H3": "p3"}},   # bloc repetit
    {"encaixar": {"H1": "p1", "H2": "p2"}},               # falta un forat
    {"encaixar": {"H1": "p1", "H2": "p2", "H3": "p9"}},   # bloc inexistent
    {"orden": ["b1"]},
])
def test_encaixar_respostes_invalides(respuesta):
    with pytest.raises(ValueError):
        _run("entrepa_n2", respuesta)


def test_completar_amb_text_fora_de_les_opcions():
    with pytest.raises(ValueError):
        _run("esmorzar_n1", {"huecos": {"H1": "pernil", "H2": "xocolata"}})


@pytest.mark.parametrize("receta_id", NUEVAS)
def test_receta_publica_no_revela_solucio(receta_id):
    receta = obtener_receta(receta_id)
    pub = receta_publica(receta)
    texto = json.dumps(pub, ensure_ascii=False)
    for clave in ("reglas", "prohibidas", "pistas_fallback", "mensajes", "explicacion_acierto",
                  "\"correcto\"", "programa_corregido", "linea_erronea", "concepto_erroneo",
                  "concepto_linea", "espera"):
        assert clave not in texto, f"{receta_id}: receta_publica conté {clave}"
    for pieza in pub.get("piezas") or []:
        assert set(pieza) <= {"id", "accion", "texto", "args"}


@pytest.mark.parametrize("receta_id", NUEVAS)
def test_contingut_complet_i_pistes_passen_el_filtre(receta_id):
    receta = obtener_receta(receta_id)
    assert len(receta["pistas_fallback"]) == 3
    for pista in receta["pistas_fallback"]:
        assert ai.pasa_filtro(pista, receta), f"{receta_id}: {pista}"
    catalogo = cargar_catalogo()
    for regla in receta["reglas"]:
        assert regla["concepto_erroneo"] in catalogo
        assert regla["resultado"] in receta["mensajes"]
    assert leccion_de_receta(receta_id) is not None


def test_llicons_i_nivell_seguent():
    for leccion in cargar_lecciones()["lecciones"]:
        for receta_id in leccion["recetas"]:
            obtener_receta(receta_id)  # totes existeixen
    assert obtener_leccion("funcions_esmorzar")["recetas"][0] == "esmorzar_n1"
    assert siguiente_receta("crepes_n1") == "crepes_n2"
    assert siguiente_receta("crepes_n3") is None
    assert siguiente_receta("esmorzar_n2") == "esmorzar_n3"
    assert siguiente_receta("batuts_2b") is None


def test_aplanar_condicio_amb_si_no():
    lineas = aplanar(obtener_receta("pasta_n1")["programa"])
    ids = [l["bloque_id"] for l in lineas]
    assert ids == ["b1", "b2", "b3", "b3a", "b3b", "b3__sino", "b3c", "b3d", "b4"]
    assert lineas[2]["hueco"] == "H1" and lineas[5]["texto"] == "Si no:"
    lineas = aplanar(obtener_receta("entrepa_n2")["programa"])
    assert [l["hueco"] for l in lineas] == [None, "H1", "H2", None, "H3"]
