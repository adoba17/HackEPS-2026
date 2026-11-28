"""Tests de les agregacions del dashboard (P2, SPEC §5.6) amb dades del seed."""

from __future__ import annotations

import json

import pytest

from backend import ai, db, estadisticas, seed

CATALOGO = {
    "BUCLE_DE_MAS": {"nombre": "Repeteix més vegades de les necessàries"},
    "BUCLE_DE_MENOS": {"nombre": "Repeteix menys vegades de les necessàries"},
    "DENTRO_FUERA_BUCLE": {"nombre": "No distingeix què va dins i què va fora"},
}


@pytest.fixture
def clase(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    catalogo = tmp_path / "catalogo.json"
    catalogo.write_text(json.dumps(CATALOGO), encoding="utf-8")
    monkeypatch.setattr(ai, "CATALOGO_PATH", catalogo)
    seed.seed_clase("3RB")
    return "3RB"


def test_resumen_platos_de_hoy(clase):
    resumen = estadisticas.resumen_platos(clase)
    assert set(resumen) == set(db.RESULTADOS)
    assert resumen["aguado"] == 11
    assert resumen["grumos"] == 2
    assert resumen["salado"] == 1
    assert resumen["perfecto"] == 4
    assert sum(resumen.values()) == 18


def test_conceptos_agrupados_con_nombres_y_ejemplos(clase):
    conceptos = estadisticas.conceptos_por_alumnos(clase)
    assert [c["concepto"] for c in conceptos] == [
        "BUCLE_DE_MAS", "BUCLE_DE_MENOS", "DENTRO_FUERA_BUCLE",
    ]
    principal = conceptos[0]
    assert principal["nombre"] == "Repeteix més vegades de les necessàries"
    assert principal["n_alumnos"] == 7
    assert "Marc" in [a["nombre"] for a in principal["alumnos"]]
    assert len(principal["ejemplos"]) == 3
    assert all(e["respuesta"] == {"huecos": {"H1": 4}} for e in principal["ejemplos"])
    assert all(e["resultado"] == "aguado" for e in principal["ejemplos"])
    assert conceptos[1]["n_alumnos"] == 2
    assert conceptos[2]["n_alumnos"] == 1


def test_atascados_solo_marc_y_julia(clase):
    atascados = estadisticas.atascados(clase)
    assert [(a["nombre"], a["fallos_seguidos"]) for a in atascados] == [
        ("Júlia", 3), ("Marc", 3),
    ]
    assert all(a["receta_id"] == "crepes_n2" for a in atascados)


def test_avanzados_ultimos_dos_sin_pistas(clase):
    assert [a["nombre"] for a in estadisticas.avanzados(clase)] == ["Laia", "Pau"]


def test_tabla_alumnos(clase):
    tabla = estadisticas.alumnos_tabla(clase)
    assert len(tabla) == 12
    marc = next(f for f in tabla if f["nombre"] == "Marc")
    assert marc["intentos"] == 3
    assert marc["aciertos"] == 0
    assert marc["pistas"] == 0
    assert marc["concepto_top"] == "BUCLE_DE_MAS"
    assert marc["ultimo_acceso"]

    laia = next(f for f in tabla if f["nombre"] == "Laia")
    assert (laia["intentos"], laia["aciertos"], laia["pistas"]) == (2, 2, 0)
    assert laia["concepto_top"] is None


def test_historial_respeta_limite_y_orden(clase):
    marc = db.obtener_o_crear_usuario("Marc", "alumno", clase)
    historial = estadisticas.historial_alumno(marc["id"], limite=2)
    assert len(historial) == 2
    assert historial[0]["id"] > historial[1]["id"]
