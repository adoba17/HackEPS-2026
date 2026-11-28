"""Tests del pla B de l'informe i la seva validació (P2, SPEC §6.C)."""

from __future__ import annotations

import json
from types import SimpleNamespace

from backend import ai

CATALOGO = {
    "BUCLE_DE_MAS": {
        "nombre": "Repeteix més vegades de les necessàries",
        "descripcion_profesor": "Creu que 'repetir N' fa N+1 voltes.",
        "idea_pizarra": "Si et dic que facis 5 salts, quants en fas?",
        "receta_refuerzo": "batuts_2b",
    }
}
ESTADISTICAS = [{
    "concepto": "BUCLE_DE_MAS",
    "nombre": "Repeteix més vegades de les necessàries",
    "n_alumnos": 2,
    "alumnos": [{"id": 1, "nombre": "Marc"}, {"id": 2, "nombre": "Júlia"}],
    "ejemplos": [],
}]
ATASCADOS = [{"alumno_id": 1, "nombre": "Marc", "fallos_seguidos": 3}]
AVANZADOS = [{"alumno_id": 3, "nombre": "Laia"}]
RECETAS = [{"id": "batuts_2b", "titulo": "Batuts"}]


def cliente_que_di(datos: dict):
    contenido = json.dumps(datos, ensure_ascii=False)
    mensaje = SimpleNamespace(message=SimpleNamespace(content=contenido))
    return SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_: SimpleNamespace(choices=[mensaje])
            )
        )
    )


def test_informe_fallback_amb_catalogo(tmp_path, monkeypatch):
    catalogo = tmp_path / "catalogo.json"
    catalogo.write_text(json.dumps(CATALOGO), encoding="utf-8")
    monkeypatch.setattr(ai, "CATALOGO_PATH", catalogo)
    monkeypatch.setattr(ai, "_cliente", lambda: None)
    ai._CACHE_INFORME.clear()

    informe = ai.generar_informe_clase(
        ESTADISTICAS, ATASCADOS, AVANZADOS, RECETAS, class_code="3RB"
    )
    assert informe["problemas"][0]["concepto_erroneo"] == "BUCLE_DE_MAS"
    assert informe["problemas"][0]["alumnos"] == ["Marc", "Júlia"]
    assert informe["problemas"][0]["explicacion_probable"] == CATALOGO["BUCLE_DE_MAS"]["descripcion_profesor"]
    assert informe["problemas"][0]["idea_pizarra"] == CATALOGO["BUCLE_DE_MAS"]["idea_pizarra"]
    assert informe["necesitan_apoyo"] == ["Marc"]
    assert informe["pueden_avanzar"] == ["Laia"]
    assert informe["propuesta_refuerzo"]["receta_id"] == "batuts_2b"
    assert informe["propuesta_refuerzo"]["grupo"] == ["Marc", "Júlia"]


def test_informe_esta_en_cache_60_segons(tmp_path, monkeypatch):
    catalogo = tmp_path / "catalogo.json"
    catalogo.write_text(json.dumps(CATALOGO), encoding="utf-8")
    monkeypatch.setattr(ai, "CATALOGO_PATH", catalogo)
    monkeypatch.setattr(ai, "_cliente", lambda: None)
    ai._CACHE_INFORME.clear()

    primero = ai.generar_informe_clase(
        ESTADISTICAS, ATASCADOS, AVANZADOS, RECETAS, class_code="3RB"
    )
    catalogo.write_text("{}", encoding="utf-8")
    segundo = ai.generar_informe_clase(
        ESTADISTICAS, ATASCADOS, AVANZADOS, RECETAS, class_code="3RB"
    )
    assert segundo == primero
    assert segundo["problemas"][0]["idea_pizarra"]


def test_la_ia_no_pot_inventar_alumnes_ni_receptes(monkeypatch):
    ai._CACHE_INFORME.clear()
    monkeypatch.setattr(
        ai, "_cliente", lambda: cliente_que_di({
            "problemas": [{
                "concepto_erroneo": "BUCLE_DE_MAS",
                "alumnos": ["Marc", "Intrús"],
                "explicacion_probable": "Prova.",
                "idea_pizarra": "Prova.",
            }],
            "necesitan_apoyo": ["Intrús", "Marc"],
            "pueden_avanzar": ["Laia"],
            "propuesta_refuerzo": {
                "grupo": ["Marc", "Intrús"],
                "receta_id": "crepes_inexistent",
                "motivo": "Prova.",
            },
        })
    )
    informe = ai.generar_informe_clase(
        ESTADISTICAS, ATASCADOS, AVANZADOS, RECETAS, class_code="3RB"
    )
    assert informe["problemas"][0]["alumnos"] == ["Marc"]
    assert informe["necesitan_apoyo"] == ["Marc"]
    assert informe["propuesta_refuerzo"] is None
