# Propietari: P1 — tests del motor (SPEC §7, taula de tests mínims).
import json

import pytest

from core.motor import (aplanar, cargar_catalogo, cargar_recetas, ejecutar, obtener_receta, receta_publica,
                        todas_las_recetas)

IDS = ["crepes_n1", "crepes_n2", "crepes_n3", "batuts_2b"]
CODIGOS = {"ORDEN_SECUENCIA", "PASO_OLVIDADO", "BUCLE_DE_MAS", "BUCLE_DE_MENOS", "DENTRO_FUERA_BUCLE", "DESPISTE"}
# v2.1 (SPEC §5.9): conceptes de les lliçons de funcions i condicions.
CODIGOS |= {"PARAMETRO_EQUIVOCADO", "FUNCION_NO_REUTILIZADA", "VALOR_FIJO_EN_FUNCION", "CONDICION_INVERTIDA"}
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
    ids = set(IDS) | {r["id"] for r in todas_las_recetas()}  # v2.1: també les de lecciones.json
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


# --- ejecutar: forma de la sortida (SPEC §5.3) -----------------------------

def test_ejecutar_forma_salida():
    out = ejecutar(obtener_receta("crepes_n2"), {"huecos": {"H1": 1}})
    assert set(out) == {"ok", "resultado", "concepto_erroneo", "linea_error", "mensaje", "frames", "explicacion_acierto"}
    assert out["frames"], "ha d'haver-hi almenys un frame"
    for f in out["frames"]:
        assert set(f) == {"i", "bloque_id", "texto", "iteracion", "estado", "olla"}
        assert set(f["estado"]) == {"ing", "vueltas", "temperatura", "servido"}
    assert out["frames"][-1]["olla"] == out["resultado"]


# --- ejecutar: casos mínims de la SPEC §7 (P1) -----------------------------

CASOS = [
    # (id, receta, respuesta, ok, resultado, concepto, linea_error) — None = no es comprova
    ("n1_orden_correcto", "crepes_n1", {"orden": ["b1", "b2", "b3", "b4", "b5", "b6"]},
     True, "perfecto", None, None),
    ("n1_ingredientes_intercambiados", "crepes_n1", {"orden": ["b2", "b1", "b3", "b4", "b5", "b6"]},
     True, "perfecto", None, None),
    ("n1_calentar_primero", "crepes_n1", {"orden": ["b5", "b1", "b2", "b3", "b4", "b6"]},
     False, "crudo", "ORDEN_SECUENCIA", "b5"),
    ("n1_servir_antes", "crepes_n1", {"orden": ["b1", "b2", "b3", "b4", "b6", "b5"]},
     False, "crudo", "ORDEN_SECUENCIA", "b6"),
    ("n2_valor_3", "crepes_n2", {"huecos": {"H1": 3}}, True, "perfecto", None, None),
    ("n2_valor_1", "crepes_n2", {"huecos": {"H1": 1}}, False, "grumos", "BUCLE_DE_MENOS", "b4"),
    ("n2_valor_4", "crepes_n2", {"huecos": {"H1": 4}}, False, "aguado", "BUCLE_DE_MAS", "b4"),
    ("n3_sin_arreglar", "crepes_n3", {"linea": "b4s", "arreglo": "a2"},
     False, "salado", "BUCLE_DE_MENOS", "b4s"),
    ("n3_correcto", "crepes_n3", {"linea": "b4s", "arreglo": "a1"}, True, "perfecto", None, None),
    ("n3_linea_equivocada", "crepes_n3", {"linea": "b1"}, False, None, "DENTRO_FUERA_BUCLE", None),
    ("batuts_valor_4", "batuts_2b", {"huecos": {"H1": 4}}, True, "perfecto", None, None),
    ("batuts_valor_5", "batuts_2b", {"huecos": {"H1": 5}}, False, "aguado", "BUCLE_DE_MAS", "b3"),
]


@pytest.mark.parametrize("receta_id,respuesta,ok,resultado,concepto,linea",
                         [c[1:] for c in CASOS], ids=[c[0] for c in CASOS])
def test_casos_minimos(receta_id, respuesta, ok, resultado, concepto, linea):
    receta = obtener_receta(receta_id)
    out = ejecutar(receta, respuesta)
    assert out["ok"] is ok
    if resultado is not None:
        assert out["resultado"] == resultado
    if ok:
        assert out["concepto_erroneo"] is None and out["linea_error"] is None
        assert out["explicacion_acierto"] == receta["explicacion_acierto"]
    else:
        assert out["concepto_erroneo"] == concepto
        assert out["explicacion_acierto"] is None
        if linea is not None:
            assert out["linea_error"] == linea
    assert out["mensaje"] == receta["mensajes"].get(out["resultado"], "")
    if out["frames"]:
        assert out["frames"][-1]["olla"] == out["resultado"]


def test_valor_fuera_de_opciones():
    with pytest.raises(ValueError):
        ejecutar(obtener_receta("crepes_n2"), {"huecos": {"H1": 7}})


# --- ejecutar: frames reals i casos extra ----------------------------------

def test_frames_reales_crepes_n2_perfecto():
    out = ejecutar(obtener_receta("crepes_n2"), {"huecos": {"H1": 3}})
    frames = out["frames"]
    assert [f["bloque_id"] for f in frames] == ["b1", "b2", "b3", "b4a", "b4a", "b4a", "b5", "b6"]
    assert [f["i"] for f in frames] == list(range(8))
    assert [f["iteracion"] for f in frames] == [None, None, None, 1, 2, 3, None, None]
    assert [f["olla"] for f in frames] == ["ingredientes"] * 3 + ["mezclando"] * 3 + ["cocinando", "perfecto"]
    calentar = frames[6]
    assert calentar["texto"] == "Escalfar a 180 graus"
    assert calentar["estado"] == {"ing": {"harina": 1, "huevo": 2, "leche": 1, "sal": 0},
                                  "vueltas": 3, "temperatura": 180, "servido": False}
    assert frames[-1]["estado"]["servido"] is True
    assert frames[0]["estado"]["ing"] == {"harina": 1, "huevo": 0, "leche": 0, "sal": 0}


def test_frames_grumos_incluye_calentar():
    frames = ejecutar(obtener_receta("crepes_n2"), {"huecos": {"H1": 1}})["frames"]
    assert [f["bloque_id"] for f in frames] == ["b1", "b2", "b3", "b4a", "b5", "b6"]
    assert frames[4]["olla"] == "cocinando" and frames[-1]["olla"] == "grumos"


def test_parada_en_paso_ultimo_frame_es_el_anterior():
    out = ejecutar(obtener_receta("crepes_n1"), {"orden": ["b1", "b2", "b3", "b4", "b6", "b5"]})
    assert out["frames"][-1]["bloque_id"] == "b4a"
    assert out["frames"][-1]["iteracion"] == 3
    assert out["frames"][-1]["olla"] == "crudo"
    assert all(f["bloque_id"] not in ("b5", "b6") for f in out["frames"])


def test_parada_en_primer_paso_sin_frames():
    out = ejecutar(obtener_receta("crepes_n1"), {"orden": ["b5", "b1", "b2", "b3", "b4", "b6"]})
    assert out["frames"] == []


def test_n3_sal_se_suma_en_cada_vuelta():
    frames = ejecutar(obtener_receta("crepes_n3"), {"linea": "b4s", "arreglo": "a2"})["frames"]
    assert frames[-1]["estado"]["ing"]["sal"] == 3


def test_n3_arreglo_a3_es_despiste():
    out = ejecutar(obtener_receta("crepes_n3"), {"linea": "b4s", "arreglo": "a3"})
    assert out["ok"] is False and out["concepto_erroneo"] == "DESPISTE"


def test_ordenar_ids_invalidos():
    with pytest.raises(ValueError):
        ejecutar(obtener_receta("crepes_n1"), {"orden": ["b1", "b1", "b3", "b4", "b5", "b6"]})


def test_ejecutar_es_determinista_y_no_muta():
    receta = obtener_receta("crepes_n2")
    copia = json.loads(json.dumps(receta))
    a = ejecutar(receta, {"huecos": {"H1": 4}})
    b = ejecutar(receta, {"huecos": {"H1": 4}})
    assert a == b and receta == copia
