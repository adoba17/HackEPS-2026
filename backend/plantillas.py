# Propietari: P2 — plantilles de receptes per a classes adaptades (v2.1, SPEC §5.9).
"""Constructors de receptes a partir de paràmetres acotats.

La IA (o el pla B) només tria paràmetres d'aquestes plantilles; aquí es munta la
recepta completa en el format de recetas.json i `validar()` comprova amb el
motor que la solució surt perfecta i que totes les opcions equivocades fallen.
Així una classe adaptada mai pot tenir una recepta impossible o regalada.
"""

from __future__ import annotations

import copy

from core.motor import ejecutar

# --- Vocabulari tancat (la IA només pot triar d'aquí) --------------------------

TEMAS_BUCLE = {
    "batut": {"plato": "batut", "titulo": "Batut", "ings": [("leche", 1, "Afegir 1 got de llet"), ("fruta", 2, "Afegir 2 peces de fruita")],
              "accion": "Batre", "nom_accio": "batre", "plat": "batut", "py": "batre()"},
    "sopa": {"plato": "sopa", "titulo": "Sopa", "ings": [("aigua", 1, "Posar 1 olla d'aigua"), ("verdura", 2, "Afegir 2 grapats de verdura")],
             "accion": "Remenar la sopa", "nom_accio": "remenar", "plat": "sopa", "py": "remenar()"},
    "pa": {"plato": "pa", "titulo": "Pa", "ings": [("harina", 2, "Afegir 2 tasses de farina"), ("aigua", 1, "Afegir 1 got d'aigua")],
           "accion": "Pastar la massa", "nom_accio": "pastar", "plat": "pa", "py": "pastar()"},
    "galetes": {"plato": "galetes", "titulo": "Galetes", "ings": [("harina", 1, "Afegir 1 tassa de farina"), ("sucre", 1, "Afegir 1 cullerada de sucre")],
                "accion": "Barrejar la massa", "nom_accio": "barrejar", "plat": "galetes", "py": "barrejar()"},
}

TEMAS_SECUENCIA = {
    "amanida": {"plato": "amanida", "titulo": "Amanida", "base": ("bol", "Posar un bol a la taula"),
                "passos": [("enciam", "Afegir l'enciam"), ("tomaquet", "Afegir el tomàquet tallat"), ("oli", "Amanir amb oli")]},
    "torrades": {"plato": "torrades", "titulo": "Torrades", "base": ("pa", "Posar una llesca de pa al plat"),
                 "passos": [("mantega", "Untar-hi mantega"), ("melmelada", "Afegir-hi melmelada")]},
    "pizza": {"plato": "pizza", "titulo": "Pizza", "base": ("massa", "Estirar la massa a la safata"),
              "passos": [("tomaquet", "Posar-hi tomàquet"), ("formatge", "Posar-hi formatge"), ("orenga", "Escampar-hi orenga")]},
}

TEMAS_FUNCION = {
    "crepe": {"plato": "crepes", "titulo": "Crepes", "funcion": "fer_crepe", "base": ("massa", "Posar 1 cullerot de massa"),
              "farcits": ["maduixa", "xocolata", "sucre", "platan"]},
    "entrepa": {"plato": "entrepa", "titulo": "Entrepans", "funcion": "fer_entrepa", "base": ("pa", "Obrir un panet"),
                "farcits": ["formatge", "pernil", "truita", "tonyina"]},
    "batut": {"plato": "batut", "titulo": "Batuts", "funcion": "fer_batut", "base": ("leche", "Posar 1 got de llet"),
              "farcits": ["maduixa", "platan", "mango", "cacau"]},
}

TEMAS_CONDICION = {
    "pasta": {"plato": "pasta", "titulo": "Pasta", "base": ("pasta", "Coure 1 ració de pasta"), "opcions": ["formatge", "tomaquet"]},
    "gelat": {"plato": "gelat", "titulo": "Gelats", "base": ("cucurutxo", "Agafar un cucurutxo"), "opcions": ["xocolata", "vainilla"]},
    "pizza": {"plato": "pizza", "titulo": "Pizza", "base": ("massa", "Estirar la massa"), "opcions": ["pernil", "verdures"]},
}

NOMS = ["Laia", "Pau", "Aina", "Biel", "Carla", "Nil", "Júlia", "Marc", "Emma", "Pol"]

PLANTILLAS = ("bucle_completar", "sequencia_ordenar", "funcio_completar", "condicio_completar")
CONCEPTOS = {
    "bucle_completar": "bucles", "sequencia_ordenar": "seqüència",
    "funcio_completar": "funcions", "condicio_completar": "condicions",
}

# Concepte erroni -> plantilla que el treballa
PLANTILLA_PER_CONCEPTE = {
    "BUCLE_DE_MAS": "bucle_completar", "BUCLE_DE_MENOS": "bucle_completar", "DENTRO_FUERA_BUCLE": "bucle_completar",
    "ORDEN_SECUENCIA": "sequencia_ordenar", "PASO_OLVIDADO": "sequencia_ordenar",
    "PARAMETRO_EQUIVOCADO": "funcio_completar", "FUNCION_NO_REUTILIZADA": "funcio_completar",
    "VALOR_FIJO_EN_FUNCION": "funcio_completar", "CONDICION_INVERTIDA": "condicio_completar",
    "DESPISTE": "bucle_completar",
}


def _b(id, accion, texto, args=None, hijos=None, sino=None):
    bloc = {"id": id, "accion": accion, "args": args or {}, "texto": texto}
    if hijos:
        bloc["hijos"] = hijos
    if sino:
        bloc["sino"] = sino
    return bloc


def _final(campo, op, valor, resultado, concepto, culpable):
    return {"cuando": "final", "si": {"campo": campo, "op": op, "valor": valor},
            "resultado": resultado, "concepto_erroneo": concepto, "culpable": culpable}


def _num_catala(n: int) -> str:
    return {1: "un", 2: "dos", 3: "tres", 4: "quatre", 5: "cinc", 6: "sis", 7: "set", 8: "vuit"}.get(n, str(n))


# --- Constructors ----------------------------------------------------------------

def bucle_completar(tema: str = "batut", veces: int = 4, nivel: int = 1) -> tuple[dict, dict]:
    t = TEMAS_BUCLE[tema]
    veces = max(2, min(int(veces), 6))
    programa = [_b(f"b{i + 1}", "anadir", texto, {"ingrediente": ing, "cantidad": q})
                for i, (ing, q, texto) in enumerate(t["ings"])]
    n = len(programa)
    programa.append(_b(f"b{n + 1}", "repetir", "Repetir [ ? ] vegades", {"veces": "@H1"},
                       hijos=[_b(f"b{n + 1}a", "remover", t["accion"])]))
    programa.append(_b(f"b{n + 2}", "servir", "Servir"))
    bucle = f"b{n + 1}"
    opcions = sorted({veces - 1 if veces > 2 else veces + 2, veces, veces + 1})
    receta = {
        "plato": t["plato"], "dia": 0, "nivel": nivel, "concepto": "bucles", "titulo": t["titulo"], "tipo": "completar",
        "enunciado": f"La recepta diu que cal {t['nom_accio']} {_num_catala(veces)} vegades. Completa el bucle.",
        "ingredientes_requeridos": {ing: q for ing, q, _ in t["ings"]},
        "programa": programa,
        "huecos": {"H1": {"opciones": [
            {"valor": v, **({"correcto": True} if v == veces else
                           {"concepto_erroneo": "BUCLE_DE_MENOS" if v < veces else "BUCLE_DE_MAS"})}
            for v in opcions]}},
        "reglas": [
            _final("vueltas", "<", veces, "grumos", "BUCLE_DE_MENOS", bucle),
            _final("vueltas", ">", veces, "aguado", "BUCLE_DE_MAS", bucle),
        ],
        "mensajes": {"perfecto": f"{t['titulo']}: perfecte!", "grumos": "Encara té grumolls…",
                     "aguado": "S'ha passat de punt…", "incompleto": "Falta alguna cosa…"},
        "pistas_fallback": [
            f"Compara quantes vegades has fet «{t['accion'].lower()}» amb el que demana la recepta.",
            f"Fixa't en la línia {n + 1}: el número decideix quantes vegades es repeteix el que hi ha a sota.",
            "Si et demanen picar de mans set cops, en piques set, ni més ni menys. Un bucle fa el mateix.",
        ],
        "prohibidas": [f"repetir {veces}", f"repeteix {veces}", f"tria el {veces}", f"posa el {veces}",
                       f"la resposta es {veces}", f"repetir {_num_catala(veces)}"],
        "explicacion_acierto": {
            "concepto": "El número d'un bucle és el nombre de voltes: en lloc d'escriure el mateix pas moltes vegades, el repeteixes.",
            "python": f"for i in range({veces}):\n    {t['py']}",
        },
    }
    return receta, {"huecos": {"H1": veces}}


def sequencia_ordenar(tema: str = "amanida", nivel: int = 1) -> tuple[dict, dict]:
    t = TEMAS_SECUENCIA[tema]
    base_ing, base_text = t["base"]
    programa = [_b("b1", "anadir", base_text, {"ingrediente": base_ing, "cantidad": 1})]
    for i, (ing, texto) in enumerate(t["passos"]):
        programa.append(_b(f"b{i + 2}", "anadir", texto, {"ingrediente": ing, "cantidad": 1}))
    ultim = f"b{len(programa) + 1}"
    programa.append(_b(ultim, "servir", "Servir"))
    ids = [b["id"] for b in programa]
    reglas = [{"cuando": "paso", "accion": "servir", "si": {"campo": "pasos_restantes", "op": ">", "valor": 0},
               "resultado": "incompleto", "concepto_erroneo": "ORDEN_SECUENCIA"}]
    for b in programa[1:-1]:
        reglas.append({"cuando": "paso", "bloque": b["id"], "si": {"campo": f"ing:{base_ing}", "op": "<", "valor": 1},
                       "resultado": "equivocado", "concepto_erroneo": "ORDEN_SECUENCIA"})
    orden_inicial = ids[1:-1][::-1] + [ids[-1], ids[0]]
    receta = {
        "plato": t["plato"], "dia": 0, "nivel": nivel, "concepto": "seqüència", "titulo": t["titulo"], "tipo": "ordenar",
        "enunciado": "Els passos s'han barrejat. Posa'ls en l'ordre que té sentit a la cuina.",
        "ingredientes_requeridos": {base_ing: 1, **{ing: 1 for ing, _ in t["passos"]}},
        "programa": programa,
        "orden_inicial": orden_inicial,
        "reglas": reglas,
        "mensajes": {"perfecto": f"{t['titulo']}: perfecte!", "equivocado": "Ui! Alguna cosa ha anat a parar fora de lloc.",
                     "incompleto": "Encara no estava llest per servir."},
        "pistas_fallback": [
            "Imagina que ho fas de debò: què ha de ser a la taula abans de posar-hi res?",
            "Mira on has posat «Servir»: et sembla el moment?",
            "Quan et vesteixes, primer els mitjons i després les sabates: cada pas necessita l'anterior.",
        ],
        "prohibidas": ["el primer pas es", "l'ordre correcte es", "servir va l'ultim"],
        "explicacion_acierto": {
            "concepto": "Una seqüència s'executa de dalt a baix: l'ordre dels passos canvia el resultat.",
            "python": "\n".join(f"pas_{i + 1}()" for i in range(len(programa) - 1)) + "\nservir()",
        },
    }
    return receta, {"orden": ids}


def funcio_completar(tema: str = "crepe", farcits: list[str] | None = None, noms: list[str] | None = None,
                     nivel: int = 1) -> tuple[dict, dict]:
    t = TEMAS_FUNCION[tema]
    farcits = [f for f in (farcits or []) if f in t["farcits"]][:2]
    for f in t["farcits"]:
        if len(farcits) >= 2:
            break
        if f not in farcits:
            farcits.append(f)
    noms = [n for n in (noms or []) if n in NOMS][:2]
    for n in NOMS:
        if len(noms) >= 2:
            break
        if n not in noms:
            noms.append(n)
    base_ing, base_text = t["base"]
    f = t["funcion"]
    funcio = _b("f1", "funcion", f"Recepta {f}(farcit, per):", {"nombre": f, "parametros": ["farcit", "per"]}, hijos=[
        _b("f1a", "anadir", base_text, {"ingrediente": base_ing, "cantidad": 1}),
        _b("f1b", "anadir", "Afegir-hi {farcit}", {"ingrediente": "@farcit", "cantidad": 1}),
        _b("f1c", "emplatar", "Emplatar per a {per}", {"plat": tema, "amb": "@farcit", "per": "@per"}),
    ])
    crides = [_b(f"b{i + 1}", "llamar", f"{f}( [ ? ] , {noms[i]})", {"funcion": f, "farcit": f"@H{i + 1}", "per": noms[i]})
              for i in range(2)]
    distractor = next(x for x in t["farcits"] if x not in farcits)
    huecos = {}
    for i in range(2):
        huecos[f"H{i + 1}"] = {"opciones": [
            {"valor": v, **({"correcto": True} if v == farcits[i] else {"concepto_erroneo": "PARAMETRO_EQUIVOCADO"})}
            for v in sorted({farcits[0], farcits[1], distractor})]}
    receta = {
        "plato": t["plato"], "dia": 0, "nivel": nivel, "concepto": "funcions", "titulo": t["titulo"], "tipo": "completar",
        "enunciado": (f"{noms[0]} vol {farcits[0]} i {noms[1]} vol {farcits[1]}. "
                      f"Ja tens la recepta {f}: tria què li passes a cada crida."),
        "ingredientes_requeridos": {base_ing: 2},
        "programa": [funcio, *crides, _b("b3", "servir", "Servir")],
        "huecos": huecos,
        "reglas": [_final(f"plat:{noms[i]}:{tema}_{farcits[i]}", "!=", 1, "equivocado", "PARAMETRO_EQUIVOCADO", f"b{i + 1}")
                   for i in range(2)],
        "mensajes": {"perfecto": "Cadascú té el seu plat!", "equivocado": "Ai! Algú ha rebut un plat que no volia.",
                     "incompleto": "Falta algun plat…"},
        "pistas_fallback": [
            "Mira els plats: cadascú ha rebut el que volia?",
            "Fixa't en el que poses dins dels parèntesis de cada crida: és el que acabarà al plat.",
            "Una màquina de sucs fa suc del que hi posis. La recepta fa el mateix amb el farcit que li passes.",
        ],
        "prohibidas": [f"posa {farcits[0]}", f"posa {farcits[1]}", f"tria {farcits[0]}", f"tria {farcits[1]}",
                       "la resposta es"],
        "explicacion_acierto": {
            "concepto": "Una funció amb paràmetres s'escriu una vegada i fa coses diferents segons el que li passes.",
            "python": (f"def {f}(farcit, per):\n    posar({base_ing})\n    afegir(farcit)\n    emplatar(per)\n\n"
                       f'{f}("{farcits[0]}", "{noms[0]}")\n{f}("{farcits[1]}", "{noms[1]}")'),
        },
    }
    return receta, {"huecos": {"H1": farcits[0], "H2": farcits[1]}}


def condicio_completar(tema: str = "gelat", noms: list[str] | None = None, nivel: int = 1) -> tuple[dict, dict]:
    t = TEMAS_CONDICION[tema]
    noms = [n for n in (noms or []) if n in NOMS][:2]
    for n in NOMS:
        if len(noms) >= 2:
            break
        if n not in noms:
            noms.append(n)
    opcio_si, opcio_no = t["opcions"]
    base_ing, base_text = t["base"]
    clientes = [{"nom": noms[0], "vol": opcio_si, "espera": f"{tema}_{opcio_si}"}, {"nom": noms[1], "vol": opcio_no, "espera": f"{tema}_{opcio_no}"}]
    receta = {
        "plato": t["plato"], "dia": 0, "nivel": nivel, "concepto": "condicions", "titulo": t["titulo"], "tipo": "completar",
        "enunciado": f"{noms[0]} vol {opcio_si} i {noms[1]} vol {opcio_no}. Completa la condició perquè cadascú rebi el seu plat.",
        "ingredientes_requeridos": {base_ing: 1},
        "clientes": clientes,
        "programa": [
            _b("b1", "anadir", base_text, {"ingrediente": base_ing, "cantidad": 1}),
            _b("b2", "si", "Si el client vol [ ? ]:", {"condicion": {"campo": "cliente:vol", "op": "==", "valor": "@H1"}},
               hijos=[_b("b2a", "emplatar", f"Posar-hi {opcio_si}", {"plat": tema, "amb": opcio_si})],
               sino=[_b("b2b", "emplatar", f"Posar-hi {opcio_no}", {"plat": tema, "amb": opcio_no})]),
            _b("b3", "servir", "Servir"),
        ],
        "huecos": {"H1": {"opciones": [
            {"valor": opcio_si, "correcto": True}, {"valor": opcio_no, "concepto_erroneo": "CONDICION_INVERTIDA"}]}},
        "reglas": [_final("plat_esperado", "<", 1, "equivocado", "CONDICION_INVERTIDA", "b2")],
        "mensajes": {"perfecto": "Cada client té el que volia!", "equivocado": "Ai! Un client ha rebut el que no volia.",
                     "incompleto": "Algú s'ha quedat sense plat…"},
        "pistas_fallback": [
            "Mira quin plat ha rebut cada client: és el que havia demanat?",
            "Fixa't en la línia de la condició: quan es compleix, s'executa el que hi ha just a sota.",
            "Si plou, agafo el paraigua; si no, les ulleres de sol. La condició tria un camí o l'altre.",
        ],
        "prohibidas": [f"tria {opcio_si}", f"posa {opcio_si}", f"vol {opcio_si}", "la resposta es"],
        "explicacion_acierto": {
            "concepto": "Una condició fa que el mateix programa triï un camí o un altre segons el client.",
            "python": f'for client in clients:\n    if client.vol == "{opcio_si}":\n        posar("{opcio_si}")\n    else:\n        posar("{opcio_no}")',
        },
    }
    return receta, {"huecos": {"H1": opcio_si}}


CONSTRUCTORES = {
    "bucle_completar": bucle_completar, "sequencia_ordenar": sequencia_ordenar,
    "funcio_completar": funcio_completar, "condicio_completar": condicio_completar,
}


# --- Validació amb el motor ---------------------------------------------------------

def _respuestas_erroneas(receta: dict, correcta: dict) -> list[dict]:
    if receta["tipo"] == "completar":
        errors = []
        for nom, forat in receta["huecos"].items():
            for o in forat["opciones"]:
                if not o.get("correcto"):
                    errors.append({"huecos": {**correcta["huecos"], nom: o["valor"]}})
        return errors
    if receta["tipo"] == "ordenar":
        return [{"orden": receta["orden_inicial"]}]
    return []


def validar(receta: dict, correcta: dict) -> bool:
    """La solució ha de sortir perfecta i totes les respostes equivocades han de fallar."""
    try:
        if not ejecutar(copy.deepcopy(receta), correcta)["ok"]:
            return False
        errores = _respuestas_erroneas(receta, correcta)
        return bool(errores) and all(not ejecutar(copy.deepcopy(receta), r)["ok"] for r in errores)
    except (ValueError, KeyError, TypeError):
        return False


def construir(plantilla: str, params: dict, receta_id: str, nivel: int = 1) -> tuple[dict, dict] | None:
    """Munta una recepta d'una plantilla amb paràmetres acotats. None si no és vàlida."""
    constructor = CONSTRUCTORES.get(plantilla)
    if constructor is None:
        return None
    permesos = {
        "bucle_completar": ("tema", "veces"), "sequencia_ordenar": ("tema",),
        "funcio_completar": ("tema", "farcits", "noms"), "condicio_completar": ("tema", "noms"),
    }[plantilla]
    temas = {"bucle_completar": TEMAS_BUCLE, "sequencia_ordenar": TEMAS_SECUENCIA,
             "funcio_completar": TEMAS_FUNCION, "condicio_completar": TEMAS_CONDICION}[plantilla]
    netos = {k: v for k, v in (params or {}).items() if k in permesos}
    if netos.get("tema") not in temas:
        netos["tema"] = next(iter(temas))
    try:
        receta, correcta = constructor(**netos, nivel=nivel)
    except (TypeError, ValueError, KeyError):
        return None
    receta["id"] = receta_id
    if not validar(receta, correcta):
        return None
    return receta, correcta
