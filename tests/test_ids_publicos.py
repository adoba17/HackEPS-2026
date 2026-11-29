"""Tests dels ids opacs que rep l'alumne (SPEC §1 i §5.7)."""

import core.motor as motor
from backend.ids_publicos import mapa_ids, originales, traducir, visible


def test_ordenar_numeracio_segueix_visualitzacio_no_solucio():
    receta = motor.obtener_receta("crepes_n1")
    mapa = mapa_ids(receta)
    # La solució és b1…b6; el mapa dona x1…x6 en l'ordre barrejat mostrat.
    assert [originales(f"x{i}", mapa) for i in range(1, 7)] == receta["orden_inicial"]
    assert [b["id"] for b in receta["programa"]] == ["b1", "b2", "b3", "b4", "b5", "b6"]
    assert mapa["b4a"] == "x7"  # els fills es numeren després dels arrels


def test_encaixar_peces_opacs_i_anada_i_tornada():
    receta = motor.obtener_receta("entrepa_n2")
    mapa = mapa_ids(receta)
    respuesta = {"encaixar": {"H1": mapa["p1"], "H2": mapa["p2"], "H3": mapa["p3"]}}
    assert all(p.startswith("y") for p in respuesta["encaixar"].values())
    original = originales(respuesta, mapa)
    assert original == {"encaixar": {"H1": "p1", "H2": "p2", "H3": "p3"}}
    assert visible(original, mapa) == respuesta


def test_traduccio_no_toca_altres_valors():
    mapa = {"x4": "b4"}
    assert traducir({"huecos": {"H1": 3}, "linea": "x4", "ok": False}, mapa) == {
        "huecos": {"H1": 3}, "linea": "b4", "ok": False,
    }
    assert originales("qualsevol", mapa) == "qualsevol"  # no és cap id


def test_arranjaments_opacs_i_barrejats():
    mapes = [mapa_ids(motor.obtener_receta(r)) for r in ("crepes_n3", "esmorzar_n3", "pasta_n2")]
    for mapa in mapes:
        assert all(v.startswith("z") for k, v in mapa.items() if k.startswith("a"))
    # La resposta correcta és sempre a1 al contingut: no pot ser sempre la primera.
    assert len({next(v for k, v in m.items() if k == "a1") for m in mapes}) > 1
    mapa = mapes[0]
    assert originales({"linea": mapa["b4s"], "arreglo": mapa["a1"]}, mapa) == {
        "linea": "b4s", "arreglo": "a1",
    }


def test_barreja_depen_de_lalumne():
    receta = motor.obtener_receta("crepes_n3")
    primer, segon = mapa_ids(receta, 1), mapa_ids(receta, 2)
    assert primer != segon  # la posició de l'opció correcta no és la mateixa
    assert originales(primer["a1"], primer) == originales(segon["a1"], segon) == "a1"


def test_bloc_de_la_recepta_corregrida_també_te_id_opac():
    mapa = mapa_ids(motor.obtener_receta("crepes_n3"))
    assert "b3s" in mapa and mapa["b3s"].startswith("x")
    assert visible({"bloque_id": "b3s"}, mapa) == {"bloque_id": mapa["b3s"]}
