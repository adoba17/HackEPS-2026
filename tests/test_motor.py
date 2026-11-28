# Propietari: P1 — tests del motor (SPEC §7, taula de tests mínims).
import json

import pytest

from core.motor import aplanar, cargar_catalogo, cargar_recetas, ejecutar, obtener_receta, receta_publica

IDS = ["crepes_n1", "crepes_n2", "crepes_n3", "batuts_2b"]
CODIGOS = {"ORDEN_SECUENCIA", "PASO_OLVIDADO", "BUCLE_DE_MAS", "BUCLE_DE_MENOS", "DENTRO_FUERA_BUCLE", "DESPISTE"}
CAMPOS_RECETA = {"id", "dia", "nivel", "concepto", "titulo", "enunciado", "tipo", "ingredientes_requeridos",
                 "programa", "reglas", "mensajes", "pistas_fallback", "prohibidas", "explicacion_acierto"}


# --- Contingut -------------------------------------------------------------

def test_recetas_se_cargan():
    data = cargar_recetas()
    assert data["version"] == 1
    assert [r["id"] for r in data["recetas"]] == IDS
    assert [d["dia"] for d in data["proximos_dias"]] == [1, 3]
    assert all(d["bloqueada"] for d in data["proximos_dias"])


@pytest.mark.parametrize("receta_id", IDS)
def test_receta_tiene_campos_completos(receta_id):
    r = obtener_receta(receta_id)
    assert CAMPOS_RECETA <= r.keys()
    assert isinstance(r["reglas"], list) and isinstance(r["mensajes"], dict)
    assert len(r["pistas_fallback"]) == 3
    assert {"perfecto", "grumos", "aguado", "incompleto"} <= r["mensajes"].keys()
    extra = {"ordenar": "orden_inicial", "completar": "huecos", "depurar": "depurar"}[r["tipo"]]
    assert extra in r


def test_reglas_completas_en_crepes():
    n2 = obtener_receta("crepes_n2")
    n1 = obtener_receta("crepes_n1")
    n3 = obtener_receta("crepes_n3")
    assert len(n2["reglas"]) == 7
    assert n1["reglas"] == n2["reglas"] and n1["mensajes"] == n2["mensajes"]
    assert len(n3["reglas"]) == 7 and n3["mensajes"] == n2["mensajes"]
    salado = [r for r in n3["reglas"] if r["resultado"] == "salado"]
    assert len(salado) == 1 and salado[0]["culpable"] == "b4s"


def test_obtener_receta_inexistente():
    with pytest.raises(KeyError):
        obtener_receta("no_existe")


def test_catalogo_se_carga():
    cat = cargar_catalogo()
    assert set(cat) == CODIGOS
    ids = set(IDS)
    for entrada in cat.values():
        assert set(entrada) == {"nombre", "descripcion_profesor", "idea_pizarra", "receta_refuerzo"}
        assert entrada["receta_refuerzo"] is None or entrada["receta_refuerzo"] in ids


def test_ideas_pizarra_sin_numeros_de_recetas():
    for codigo, entrada in cargar_catalogo().items():
        idea = entrada["idea_pizarra"]
        for prohibido in ("1", "2", "3", "4", "180"):
            assert prohibido not in idea, f"{codigo}: idea_pizarra conté '{prohibido}'"


# --- receta_publica --------------------------------------------------------

@pytest.mark.parametrize("receta_id", IDS)
def test_receta_publica_no_revela_solucion(receta_id):
    pub = receta_publica(obtener_receta(receta_id))
    texto = json.dumps(pub, ensure_ascii=False)
    for clave in ("reglas", "prohibidas", "pistas_fallback", "mensajes", "explicacion_acierto",
                  "\"correcto\"", "programa_corregido", "linea_erronea", "concepto_erroneo"):
        assert clave not in texto, f"{receta_id}: receta_publica conté {clave}"
    for hueco in pub.get("huecos", {}).values():
        assert all(set(o) == {"valor"} for o in hueco["opciones"])
    if "depurar" in pub:
        assert set(pub["depurar"]) == {"arreglos"}
        assert all(set(a) == {"id", "texto"} for a in pub["depurar"]["arreglos"])


def test_receta_publica_no_muta_original():
    original = obtener_receta("crepes_n3")
    receta_publica(original)
    assert "reglas" in original and "programa_corregido" in original["depurar"]


# --- aplanar ---------------------------------------------------------------

def test_aplanar_crepes_n2():
    lineas = aplanar(obtener_receta("crepes_n2")["programa"])
    assert [l["numero"] for l in lineas] == [1, 2, 3, 4, 5, 6, 7]
    assert [l["bloque_id"] for l in lineas] == ["b1", "b2", "b3", "b4", "b4a", "b5", "b6"]
    por_id = {l["bloque_id"]: l for l in lineas}
    assert por_id["b4"] == {"numero": 4, "bloque_id": "b4", "texto": "Repetir [ ? ] vegades", "sangria": 0, "hueco": "H1"}
    assert por_id["b4a"]["numero"] == 5 and por_id["b4a"]["sangria"] == 1 and por_id["b4a"]["hueco"] is None
    assert all(l["hueco"] is None for l in lineas if l["bloque_id"] != "b4")


# --- ejecutar (provisional: només forma) -----------------------------------

def test_ejecutar_forma_salida():
    out = ejecutar(obtener_receta("crepes_n2"), {"huecos": {"H1": 1}})
    assert set(out) == {"ok", "resultado", "concepto_erroneo", "linea_error", "mensaje", "frames", "explicacion_acierto"}
    assert out["frames"], "ha d'haver-hi almenys un frame"
    for f in out["frames"]:
        assert set(f) == {"i", "bloque_id", "texto", "iteracion", "estado", "olla"}
        assert set(f["estado"]) == {"ing", "vueltas", "temperatura", "servido"}
    assert out["frames"][-1]["olla"] == out["resultado"]
