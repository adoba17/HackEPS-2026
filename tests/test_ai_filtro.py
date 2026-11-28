"""Test obligatori del filtre anti-fuites (P2, SPEC §6.A).

Les receptes de l'especificació s'usen com a mostra mentre P1 no lliura
recetas.json; si ja existeixen receptes reals, també es comproven.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import ai

RECEPTAS_ESPECIFICACION = [
    {
        "id": "crepes_n1",
        "prohibidas": ["l'ordre correcte es", "el primer pas es", "servir va l'ultim"],
        "pistas_fallback": [
            "Pensa com ho faries a la cuina real: què cal tenir abans de poder escalfar?",
            "Mira on has posat 'servir': et sembla el moment de servir?",
            "Una recepta es llegeix de dalt a baix, com un llibre: cada pas depèn dels anteriors.",
        ],
    },
    {
        "id": "crepes_n2",
        "prohibidas": [
            "repetir 3", "repeteix 3", "repetir tres", "tria el 3",
            "posa el 3", "opcio 3", "la resposta es 3",
        ],
        "pistas_fallback": [
            "Mira la massa: què ha passat? Quantes vegades l'has remenat comparat amb el que demana la recepta?",
            "Fixa't en la línia 4: el número que hi poses decideix quantes vegades es repeteix el que hi ha a sota.",
            "Si et demanen fer 5 salts, en fas exactament 5: ni 4 ni 6. Un bucle fa el mateix amb el que té a dins.",
        ],
    },
    {
        "id": "crepes_n3",
        "prohibidas": [
            "linia 5", "linea 5", "la linia de la sal",
            "opcio a1", "treu la sal del bucle",
        ],
        "pistas_fallback": [
            "Les crepes surten salades. Quantes vegades creus que s'ha afegit la sal?",
            "Observa què es repeteix a cada volta del bucle: tot el que hi ha a dins es fa cada cop.",
            "Si cada cop que remenes una sopa hi tires sal, al final serà salada. La sal només cal posar-la un cop.",
        ],
    },
    {
        "id": "batuts_2b",
        "prohibidas": [
            "repetir 4", "repeteix 4", "repetir quatre", "tria el 4",
            "posa el 4", "opcio 4", "la resposta es 4",
        ],
        "pistas_fallback": [
            "Compara quantes vegades has batut amb el que demana la recepta.",
            "Fixa't en la línia 3: el número decideix quantes vegades es repeteix el que hi ha a sota.",
            "Si et diuen que piquis de mans 6 cops, en piques 6, ni més ni menys. El bucle funciona igual.",
        ],
    },
]


def recetas_a_provar():
    recetas = list(RECEPTAS_ESPECIFICACION)
    path = Path(__file__).resolve().parent.parent / "core" / "contenido" / "recetas.json"
    try:
        with path.open(encoding="utf-8") as archivo:
            datos = json.load(archivo)
        if isinstance(datos, dict):
            recetas.extend(datos.get("recetas", []))
    except (OSError, ValueError):
        pass
    return recetas


def cliente_que_di(texto: str):
    contenido = json.dumps({"texto": texto}, ensure_ascii=False)
    mensaje = SimpleNamespace(message=SimpleNamespace(content=contenido))
    return SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **_: SimpleNamespace(choices=[mensaje])
            )
        )
    )


@pytest.mark.parametrize("receta", recetas_a_provar(), ids=lambda r: r.get("id", "?"))
def test_les_pistes_fallback_passen_el_filtre(receta):
    assert receta["pistas_fallback"], f"{receta['id']} no té pistes fallback"
    for nivel, texto in enumerate(receta["pistas_fallback"], start=1):
        assert ai.pasa_filtro(texto, receta), (
            f"{receta['id']} pista {nivel}: «{texto}» no passa el filtre"
        )


@pytest.mark.parametrize(
    "texto",
    [
        "Tria el 3 perquè la recepta ho demana.",
        "Has de repetir 3 vegades.",
        "Opció 3: la que fa la massa fina.",
        "La resposta és 3, fixes-t'hi.",
    ],
)
def test_el_filtre_rebutja_fuites_de_la_resposta(texto):
    receta = RECEPTAS_ESPECIFICACION[1]
    assert ai.pasa_filtro(texto, receta) is False


def test_el_filtre_rebutja_text_llarg_i_mes_de_dues_frases():
    receta = RECEPTAS_ESPECIFICACION[1]
    assert ai.pasa_filtro("Mira la massa. " * 25, receta) is False
    assert ai.pasa_filtro("Una. Dues. Tres.", receta) is False
    assert ai.pasa_filtro("Mira la massa amb calma.", receta) is True


def test_sense_ia_retorna_la_pista_fallback(monkeypatch):
    receta = RECEPTAS_ESPECIFICACION[1]
    monkeypatch.setattr(ai, "_cliente", lambda: None)
    for nivel in (1, 2, 3):
        resultado = ai.generar_pista(
            receta, {"huecos": {"H1": 1}}, "grumos", "BUCLE_DE_MENOS",
            nivel, [], [],
        )
        assert resultado == {
            "texto": receta["pistas_fallback"][nivel - 1],
            "origen": "fallback",
        }


def test_pista_de_ia_acceptada_i_repetida(monkeypatch):
    receta = RECEPTAS_ESPECIFICACION[1]
    monkeypatch.setattr(ai, "_cliente", lambda: cliente_que_di("Compara les voltes amb la recepta."))
    aceptada = ai.generar_pista(
        receta, {}, "grumos", "BUCLE_DE_MENOS", 1, [], []
    )
    assert aceptada["origen"] == "ia"
    assert aceptada["texto"] == "Compara les voltes amb la recepta."

    repetida = ai.generar_pista(
        receta, {}, "grumos", "BUCLE_DE_MENOS", 2,
        ["Compara les voltes amb la recepta."], [],
    )
    assert repetida["origen"] == "fallback"


def test_pista_de_ia_amb_fuita_cau_al_fallback(monkeypatch):
    receta = RECEPTAS_ESPECIFICACION[1]
    monkeypatch.setattr(ai, "_cliente", lambda: cliente_que_di("Tria el 3."))
    resultado = ai.generar_pista(receta, {}, "grumos", "BUCLE_DE_MENOS", 1, [], [])
    assert resultado["origen"] == "fallback"
    assert resultado["texto"] == receta["pistas_fallback"][0]
