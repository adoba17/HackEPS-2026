"""Tests del seed de demo (P2, SPEC §8)."""

from __future__ import annotations

import sqlite3

import pytest

from backend import db, seed, estadisticas


@pytest.fixture
def clase(tmp_path, monkeypatch):
    monkeypatch.setenv("CUINA_DB_PATH", str(tmp_path / "cuina.db"))
    return seed.seed_clase("3rb")


def _filas(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def test_seed_crea_12_alumnes_i_un_professor(clase, tmp_path):
    assert clase["ok"] is True and clase["creado"] is True
    db_path = tmp_path / "cuina.db"
    assert _filas(db_path, "SELECT COUNT(*) FROM usuarios")[0][0] == 13
    assert _filas(db_path, "SELECT COUNT(*) FROM usuarios WHERE rol='alumno'")[0][0] == 12
    assert _filas(db_path, "SELECT COUNT(*) FROM usuarios WHERE rol='profesor'")[0][0] == 1
    assert _filas(db_path, "SELECT COUNT(DISTINCT class_code) FROM usuarios")[0][0] == 1
    assert _filas(db_path, "SELECT class_code FROM usuarios LIMIT 1")[0][0] == "3RB"


def test_patrones_y_encallados(clase, tmp_path):
    db_path = tmp_path / "cuina.db"
    consulta = """
        SELECT i.resultado, i.concepto_erroneo, i.respuesta_json, i.correcto
        FROM intentos i JOIN usuarios u ON u.id = i.alumno_id
        WHERE u.nombre = ? ORDER BY i.id
    """
    marcus = _filas(db_path, consulta, ("Marc",))
    assert len(marcus) == 3
    assert all(f[0] == "aguado" and f[1] == "BUCLE_DE_MAS" for f in marcus)
    assert all("H1" in f[2] and "4" in f[2] for f in marcus)
    assert all(f[3] == 0 for f in marcus)

    assert len(_filas(db_path, consulta, ("Júlia",))) == 3
    assert len(_filas(db_path, consulta, ("Pol",))) == 1
    assert _filas(db_path, consulta, ("Emma",))[0][1] == "BUCLE_DE_MENOS"
    sara = _filas(db_path, consulta, ("Sara",))[0]
    assert sara[1] == "DENTRO_FUERA_BUCLE"
    assert '"linea": "b1"' in sara[2]  # línia equivocada, no l'arranjament


def test_avanzados_con_dos_aciertos_sin_pistas(clase):
    for nombre in ("Laia", "Pau"):
        usuario = db.obtener_o_crear_usuario(nombre, "alumno", "3RB")
        historial = estadisticas.historial_alumno(usuario["id"])
        assert len(historial) == 2
        assert all(f["correcto"] == 1 for f in historial)
        assert all(f["pistas_usadas"] == 0 for f in historial)
        assert all(f["resultado"] == "perfecto" for f in historial)


def test_seed_es_idempotente(clase, tmp_path):
    db_path = tmp_path / "cuina.db"
    otra_vez = seed.seed_clase("3RB")
    assert otra_vez["ok"] is True and otra_vez["creado"] is False
    assert _filas(db_path, "SELECT COUNT(*) FROM usuarios")[0][0] == 13
    assert _filas(db_path, "SELECT COUNT(*) FROM intentos")[0][0] == 18
