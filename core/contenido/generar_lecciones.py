"""Genera core/contenido/lecciones.json (v2.2).

Ús (des de l'arrel del repo): python core/contenido/generar_lecciones.py core/contenido/lecciones.json
El JSON és la font que llegeix el motor; aquest script només ajuda a mantenir-lo.
"""
import json
import sys


def B(id, accion, texto, args=None, hijos=None, sino=None):
    b = {"id": id, "accion": accion, "args": args or {}, "texto": texto}
    if hijos:
        b["hijos"] = hijos
    if sino:
        b["sino"] = sino
    return b


def paso(si, resultado, concepto, accion=None, bloque=None):
    r = {"cuando": "paso", "si": si, "resultado": resultado, "concepto_erroneo": concepto}
    if accion:
        r["accion"] = accion
    if bloque:
        r["bloque"] = bloque
    return r


def final(si, resultado, concepto, culpable):
    return {"cuando": "final", "si": si, "resultado": resultado, "concepto_erroneo": concepto, "culpable": culpable}


def c(campo, op, valor):
    return {"campo": campo, "op": op, "valor": valor}


# --- Lliçó 1 · Seqüència: l'entrepà ---------------------------------------

ENT_PROGRAMA = [
    B("b1", "anadir", "Posar 1 llesca de pa al plat", {"ingrediente": "pa", "cantidad": 1}),
    B("b2", "anadir", "Sucar el pa amb tomàquet", {"ingrediente": "tomaquet", "cantidad": 1}),
    B("b3", "anadir", "Tirar-hi un raig d'oli", {"ingrediente": "oli", "cantidad": 1}),
    B("b4", "anadir", "Posar-hi 1 llesca de formatge", {"ingrediente": "formatge", "cantidad": 1}),
    B("b5", "anadir", "Tapar amb una altra llesca de pa", {"ingrediente": "pa", "cantidad": 1}),
    B("b6", "servir", "Servir"),
]
ENT_MENSAJES = {
    "perfecto": "Entrepà perfecte!",
    "equivocado": "Ui! L'entrepà s'ha desmuntat: alguna cosa ha anat a parar fora del pa.",
    "incompleto": "L'entrepà no està acabat… o l'has tapat massa aviat?",
    "crudo": "Ep! Encara no estava llest per servir.",
}

entrepa_n1 = {
    "id": "entrepa_n1", "plato": "entrepa", "dia": 1, "nivel": 1, "concepto": "seqüència", "titulo": "Entrepà", "tipo": "ordenar",
    "enunciado": "Els passos per fer un entrepà de pa amb tomàquet i formatge s'han barrejat. Posa'ls en l'ordre que té sentit.",
    "ingredientes_requeridos": {"pa": 2, "tomaquet": 1, "oli": 1, "formatge": 1},
    "programa": ENT_PROGRAMA,
    "orden_inicial": ["b4", "b6", "b2", "b5", "b1", "b3"],
    "reglas": [
        paso(c("pasos_restantes", ">", 0), "incompleto", "ORDEN_SECUENCIA", accion="servir"),
        paso(c("ing:pa", "<", 1), "equivocado", "ORDEN_SECUENCIA", bloque="b2"),
        paso(c("ing:pa", "<", 1), "equivocado", "ORDEN_SECUENCIA", bloque="b3"),
        paso(c("ing:pa", "<", 1), "equivocado", "ORDEN_SECUENCIA", bloque="b4"),
        paso(c("ing:formatge", ">=", 1), "equivocado", "ORDEN_SECUENCIA", bloque="b2"),
        paso(c("ing:formatge", "<", 1), "incompleto", "ORDEN_SECUENCIA", bloque="b5"),
        final(c("ingredientes_faltan", ">", 0), "incompleto", "PASO_OLVIDADO", "b6"),
    ],
    "mensajes": ENT_MENSAJES,
    "pistas_fallback": [
        "Imagina que el fas de debò: què ha de ser al plat abans de posar-hi res a sobre?",
        "Mira on has posat «Tapar amb una altra llesca de pa»: et sembla el moment?",
        "Quan et vesteixes, primer els mitjons i després les sabates: cada pas necessita l'anterior.",
    ],
    "prohibidas": ["el primer pas es", "l'ordre correcte es", "primer posa el pa", "servir va l'ultim"],
    "explicacion_acierto": {
        "concepto": "Una seqüència és una llista de passos que s'executen d'un en un, de dalt a baix. Si en canvies l'ordre, el resultat canvia.",
        "python": "posar(pa)\nsucar(tomaquet)\ntirar(oli)\nposar(formatge)\ntapar(pa)\nservir()",
    },
}

entrepa_n2 = {
    "id": "entrepa_n2", "plato": "entrepa", "dia": 1, "nivel": 2, "concepto": "seqüència", "titulo": "Entrepà", "tipo": "encaixar",
    "enunciado": "A la recepta li falten passos! Arrossega els blocs que hi toquen als forats. Compte: n'hi ha que no són d'aquesta recepta.",
    "ingredientes_requeridos": {"pa": 2, "tomaquet": 1, "formatge": 1},
    "programa": [
        B("b1", "anadir", "Posar 1 llesca de pa al plat", {"ingrediente": "pa", "cantidad": 1}),
        B("h1", "hueco", "[ ? ]", {"hueco": "H1"}),
        B("h2", "hueco", "[ ? ]", {"hueco": "H2"}),
        B("b4", "anadir", "Tapar amb una altra llesca de pa", {"ingrediente": "pa", "cantidad": 1}),
        B("h3", "hueco", "[ ? ]", {"hueco": "H3"}),
    ],
    "piezas": [
        B("p1", "anadir", "Sucar el pa amb tomàquet", {"ingrediente": "tomaquet", "cantidad": 1}),
        B("p2", "anadir", "Posar-hi 1 llesca de formatge", {"ingrediente": "formatge", "cantidad": 1}),
        B("p3", "servir", "Servir"),
        B("p4", "calentar", "Escalfar el forn a 180 graus", {"grados": 180}),
        B("p5", "anadir", "Afegir una cullerada de sucre", {"ingrediente": "sucre", "cantidad": 1}),
    ],
    "reglas": [
        paso(c("pasos_restantes", ">", 0), "incompleto", "ORDEN_SECUENCIA", accion="servir"),
        paso(c("ing:formatge", "<", 1), "incompleto", "ORDEN_SECUENCIA", bloque="b4"),
        paso(c("ing:formatge", ">=", 1), "equivocado", "ORDEN_SECUENCIA", bloque="p1"),
        final(c("ing:sucre", ">", 0), "equivocado", "DESPISTE", "p5"),
        final(c("temperatura", ">", 0), "equivocado", "DESPISTE", "p4"),
        final(c("ingredientes_faltan", ">", 0), "incompleto", "PASO_OLVIDADO", "b4"),
    ],
    "mensajes": {
        "perfecto": "Entrepà perfecte!",
        "equivocado": "Ecs! Aquest entrepà porta coses que no hi toquen, o en un ordre estrany.",
        "incompleto": "L'entrepà no està acabat o no s'ha servit.",
    },
    "pistas_fallback": [
        "Llegeix la recepta en veu alta de dalt a baix: falta algun pas o n'hi sobra algun?",
        "Fixa't en l'últim forat: què ha de passar quan l'entrepà ja està tapat?",
        "Muntar un entrepà és com fer una torre de blocs: cada peça va a sobre de l'anterior.",
    ],
    "prohibidas": ["arrossega servir", "posa servir", "el bloc p", "no posis el sucre"],
    "explicacion_acierto": {
        "concepto": "Has completat una seqüència triant les instruccions que hi falten i descartant les que sobren: un programa només fa exactament el que hi escrius.",
        "python": "posar(pa)\nsucar(tomaquet)\nposar(formatge)\ntapar(pa)\nservir()",
    },
}

# --- Lliçó 3 · Funcions amb paràmetres: l'esmorzar --------------------------


def fer_crepe(ingredient_farcit="@farcit", texto_farcit="Afegir-hi {farcit}"):
    return B("f1", "funcion", "Recepta fer_crepe(farcit, per):",
             {"nombre": "fer_crepe", "parametros": ["farcit", "per"]},
             hijos=[
                 B("f1a", "anadir", "Posar 1 cullerot de massa", {"ingrediente": "massa", "cantidad": 1}),
                 B("f1b", "calentar", "Coure-la a 180 graus", {"grados": 180}),
                 B("f1c", "anadir", texto_farcit, {"ingrediente": ingredient_farcit, "cantidad": 1}),
                 B("f1d", "emplatar", "Emplatar la crepe de {farcit} per a {per}",
                   {"plat": "crepe", "amb": "@farcit", "per": "@per"}),
             ])


def crida(id, farcit, per, texto=None):
    return B(id, "llamar", texto or f"fer_crepe({farcit}, {per})",
             {"funcion": "fer_crepe", "farcit": farcit, "per": per})


ESM_PY = ('def fer_crepe(farcit, per):\n    posar(massa)\n    coure(180)\n    afegir(farcit)\n'
          '    emplatar("crepe", farcit, per)\n\n')

esmorzar_n1 = {
    "id": "esmorzar_n1", "plato": "crepes", "dia": 3, "nivel": 1, "concepto": "funcions", "titulo": "Esmorzar", "tipo": "completar",
    "enunciado": "La Laia vol una crepe de maduixa i en Pau, una de xocolata. Ja tens la recepta fer_crepe: tria què li passes a cada crida.",
    "ingredientes_requeridos": {"massa": 2},
    "programa": [
        fer_crepe(),
        crida("b1", "@H1", "Laia", "fer_crepe( [ ? ] , Laia)"),
        crida("b2", "@H2", "Pau", "fer_crepe( [ ? ] , Pau)"),
        B("b3", "servir", "Servir l'esmorzar"),
    ],
    "huecos": {
        "H1": {"opciones": [{"valor": "maduixa", "correcto": True},
                            {"valor": "xocolata", "concepto_erroneo": "PARAMETRO_EQUIVOCADO"},
                            {"valor": "sucre", "concepto_erroneo": "PARAMETRO_EQUIVOCADO"}]},
        "H2": {"opciones": [{"valor": "maduixa", "concepto_erroneo": "PARAMETRO_EQUIVOCADO"},
                            {"valor": "xocolata", "correcto": True},
                            {"valor": "sucre", "concepto_erroneo": "PARAMETRO_EQUIVOCADO"}]},
    },
    "reglas": [
        final(c("plat:Laia:crepe_maduixa", "!=", 1), "equivocado", "PARAMETRO_EQUIVOCADO", "b1"),
        final(c("plat:Pau:crepe_xocolata", "!=", 1), "equivocado", "PARAMETRO_EQUIVOCADO", "b2"),
    ],
    "mensajes": {
        "perfecto": "Esmorzar perfecte! Cadascú té la seva crepe.",
        "equivocado": "Ai! Algú ha rebut una crepe que no volia.",
        "incompleto": "Falta alguna crepe a l'esmorzar…",
    },
    "pistas_fallback": [
        "Mira els plats: cadascú ha rebut el que volia?",
        "Fixa't en el que poses dins dels parèntesis de cada crida: és el que acabarà dins la crepe.",
        "Una màquina de sucs fa suc del que hi posis: si hi poses pomes, surt suc de poma. La recepta funciona igual amb el farcit.",
    ],
    "prohibidas": ["posa maduixa", "posa xocolata", "tria maduixa", "tria xocolata", "laia maduixa", "pau xocolata", "la resposta es"],
    "explicacion_acierto": {
        "concepto": "Has fet servir una funció amb paràmetres: la recepta s'escriu una sola vegada i, a cada crida, li dius el farcit i per a qui és. El mateix codi fa plats diferents.",
        "python": ESM_PY + 'fer_crepe("maduixa", "Laia")\nfer_crepe("xocolata", "Pau")\nservir()',
    },
}

esmorzar_n2 = {
    "id": "esmorzar_n2", "plato": "crepes", "dia": 3, "nivel": 2, "concepto": "funcions", "titulo": "Esmorzar", "tipo": "encaixar",
    "enunciado": "Venen tres amics: l'Aina vol maduixa, en Biel xocolata i la Carla sucre. Arrossega als forats les crides que fan l'esmorzar de cadascú.",
    "ingredientes_requeridos": {"massa": 3},
    "programa": [
        fer_crepe(),
        B("h1", "hueco", "[ ? ]", {"hueco": "H1"}),
        B("h2", "hueco", "[ ? ]", {"hueco": "H2"}),
        B("h3", "hueco", "[ ? ]", {"hueco": "H3"}),
        B("b9", "servir", "Servir l'esmorzar"),
    ],
    "piezas": [
        crida("p1", "maduixa", "Aina"),
        crida("p2", "xocolata", "Biel"),
        crida("p3", "sucre", "Carla"),
        B("p4", "anadir", "Afegir 1 maduixa", {"ingrediente": "maduixa", "cantidad": 1}),
        crida("p5", "xocolata", "Aina"),
    ],
    "reglas": [
        final(c("platos_total", "<", 3), "incompleto", "FUNCION_NO_REUTILIZADA", "f1"),
        final(c("plat:Aina:crepe_maduixa", "!=", 1), "equivocado", "PARAMETRO_EQUIVOCADO", "f1"),
    ],
    "mensajes": {
        "perfecto": "Tres crepes, tres amics contents!",
        "equivocado": "Ui! L'Aina no té la crepe que volia.",
        "incompleto": "Falta una crepe: algú s'ha quedat sense esmorzar.",
    },
    "pistas_fallback": [
        "Compta els plats que han sortit: n'hi ha un per a cada amic?",
        "Fixa't en els blocs que has arrossegat: tots fan servir la recepta fer_crepe?",
        "Si cada matí has d'explicar com es lliga una sabata, és més ràpid dir «lliga-te-les». Fer servir una recepta ja feta és el mateix.",
    ],
    "prohibidas": ["arrossega fer_crepe(maduixa", "no facis servir afegir", "la resposta es"],
    "explicacion_acierto": {
        "concepto": "Has reutilitzat la mateixa funció tres vegades amb paràmetres diferents. Aquest és el gran avantatge de les funcions: s'escriuen una vegada i es fan servir sempre que calgui.",
        "python": ESM_PY + 'fer_crepe("maduixa", "Aina")\nfer_crepe("xocolata", "Biel")\nfer_crepe("sucre", "Carla")\nservir()',
    },
}

esmorzar_n3 = {
    "id": "esmorzar_n3", "plato": "crepes", "dia": 3, "nivel": 3, "concepto": "funcions", "titulo": "Esmorzar", "tipo": "depurar",
    "enunciado": "En Pau ha demanat xocolata, però la seva crepe també surt de maduixa! Troba la línia de la recepta que falla i tria com arreglar-la.",
    "ingredientes_requeridos": {"massa": 2},
    "programa": [
        fer_crepe("maduixa", "Afegir-hi maduixa"),
        crida("b1", "maduixa", "Laia"),
        crida("b2", "xocolata", "Pau"),
        B("b3", "servir", "Servir l'esmorzar"),
    ],
    "depurar": {
        "linea_erronea": "f1c",
        "concepto_linea": "VALOR_FIJO_EN_FUNCION",
        "arreglos": [
            {"id": "a1", "texto": "Canviar «maduixa» pel paràmetre farcit", "correcto": True},
            {"id": "a2", "texto": "Cridar fer_crepe només una vegada", "concepto_erroneo": "FUNCION_NO_REUTILIZADA"},
            {"id": "a3", "texto": "Canviar l'ordre de les dues crides", "concepto_erroneo": "DESPISTE"},
        ],
        "programa_corregido": [
            fer_crepe(),
            crida("b1", "maduixa", "Laia"),
            crida("b2", "xocolata", "Pau"),
            B("b3", "servir", "Servir l'esmorzar"),
        ],
    },
    "reglas": [
        final(c("ing:xocolata", "<", 1), "equivocado", "VALOR_FIJO_EN_FUNCION", "f1c"),
        final(c("ing:maduixa", ">", 1), "equivocado", "VALOR_FIJO_EN_FUNCION", "f1c"),
    ],
    "mensajes": {
        "perfecto": "Ara sí: maduixa per a la Laia i xocolata per a en Pau!",
        "equivocado": "Una altra vegada maduixa per a tothom…",
        "incompleto": "Falta alguna crepe a l'esmorzar…",
    },
    "pistas_fallback": [
        "Què passa amb el farcit que li dones a la crida d'en Pau? Arriba fins a la crepe?",
        "Mira els passos de dins la recepta fer_crepe: quin fa servir el que li passes i quin no?",
        "Una carta que diu «Estimada Maria» sempre serà per a la Maria. Si vols que serveixi per a qualsevol amic, què hi has d'escriure?",
    ],
    "prohibidas": ["linia 4", "linea 4", "afegir-hi maduixa", "opcio a1", "posa farcit", "canvia maduixa per farcit"],
    "explicacion_acierto": {
        "concepto": "Dins una funció cal fer servir els paràmetres, no valors fixos: així la mateixa recepta serveix per a qualsevol farcit.",
        "python": ESM_PY + 'fer_crepe("maduixa", "Laia")\nfer_crepe("xocolata", "Pau")\nservir()',
    },
}

# --- Lliçó 4 · Condicions: pasta a la carta ---------------------------------

CLIENTES = [
    {"nom": "Anna", "vol": "formatge", "espera": "pasta_formatge"},
    {"nom": "Pau", "vol": "tomaquet", "espera": "pasta_tomaquet"},
]


def programa_pasta(valor_condicion, texto_condicion):
    return [
        B("b1", "calentar", "Bullir l'aigua a 100 graus", {"grados": 100}),
        B("b2", "anadir", "Coure 1 ració de pasta", {"ingrediente": "pasta", "cantidad": 1}),
        B("b3", "si", texto_condicion,
          {"condicion": {"campo": "cliente:vol", "op": "==", "valor": valor_condicion}},
          hijos=[
              B("b3a", "anadir", "Afegir formatge ratllat", {"ingrediente": "formatge", "cantidad": 1}),
              B("b3b", "emplatar", "Emplatar la pasta amb formatge", {"plat": "pasta", "amb": "formatge"}),
          ],
          sino=[
              B("b3c", "anadir", "Afegir salsa de tomàquet", {"ingrediente": "tomaquet", "cantidad": 1}),
              B("b3d", "emplatar", "Emplatar la pasta amb tomàquet", {"plat": "pasta", "amb": "tomaquet"}),
          ]),
        B("b4", "servir", "Servir el plat"),
    ]


PASTA_PY = ('for client in clients:\n    bullir(100)\n    coure(pasta)\n    if client.vol == "formatge":\n'
            '        afegir(formatge)\n    else:\n        afegir(tomaquet)\n    servir()')
PASTA_MENSAJES = {
    "perfecto": "Els dos clients tenen el plat que volien!",
    "equivocado": "Ai! Un client ha rebut un plat que no havia demanat.",
    "incompleto": "Un client s'ha quedat sense plat…",
}

pasta_n1 = {
    "id": "pasta_n1", "plato": "pasta", "dia": 4, "nivel": 1, "concepto": "condicions", "titulo": "Pasta", "tipo": "completar",
    "enunciado": "L'Anna vol la pasta amb formatge i en Pau amb tomàquet. El mateix programa cuina per als dos: completa la condició perquè cadascú rebi el seu plat.",
    "ingredientes_requeridos": {"pasta": 1},
    "clientes": CLIENTES,
    "programa": programa_pasta("@H1", "Si el client vol [ ? ]:"),
    "huecos": {
        "H1": {"opciones": [{"valor": "formatge", "correcto": True},
                            {"valor": "tomaquet", "concepto_erroneo": "CONDICION_INVERTIDA"},
                            {"valor": "pasta", "concepto_erroneo": "CONDICION_INVERTIDA"}]},
    },
    "reglas": [final(c("plat_esperado", "<", 1), "equivocado", "CONDICION_INVERTIDA", "b3")],
    "mensajes": PASTA_MENSAJES,
    "pistas_fallback": [
        "Mira quin plat ha rebut cada client: és el que havia demanat?",
        "Fixa't en la línia de la condició: quan es compleix, s'executa el que hi ha just a sota.",
        "Si plou, agafo el paraigua; si no, les ulleres de sol. Una condició tria un camí o l'altre.",
    ],
    "prohibidas": ["tria formatge", "posa formatge", "vol formatge", "la resposta es"],
    "explicacion_acierto": {
        "concepto": "Has fet servir una condició: si es compleix, el programa fa una cosa; si no, en fa una altra. El mateix codi s'adapta a cada client.",
        "python": PASTA_PY,
    },
}

pasta_n2 = {
    "id": "pasta_n2", "plato": "pasta", "dia": 4, "nivel": 2, "concepto": "condicions", "titulo": "Pasta", "tipo": "depurar",
    "enunciado": "L'Anna ha rebut pasta amb tomàquet i en Pau amb formatge: tot al revés! Troba la línia que falla i tria com arreglar-la.",
    "ingredientes_requeridos": {"pasta": 1},
    "clientes": CLIENTES,
    "programa": programa_pasta("tomaquet", "Si el client vol tomàquet:"),
    "depurar": {
        "linea_erronea": "b3",
        "concepto_linea": "CONDICION_INVERTIDA",
        "arreglos": [
            {"id": "a1", "texto": "Canviar la pregunta per «Si el client vol formatge»", "correcto": True},
            {"id": "a2", "texto": "Treure la pregunta i posar formatge a tothom", "concepto_erroneo": "CONDICION_INVERTIDA"},
            {"id": "a3", "texto": "Bullir l'aigua a més graus", "concepto_erroneo": "DESPISTE"},
        ],
        "programa_corregido": programa_pasta("formatge", "Si el client vol formatge:"),
    },
    "reglas": [final(c("plat_esperado", "<", 1), "equivocado", "CONDICION_INVERTIDA", "b3")],
    "mensajes": PASTA_MENSAJES,
    "pistas_fallback": [
        "Quin plat ha rebut l'Anna i quin en Pau? Era el que havien demanat?",
        "Observa quina pregunta fa el programa a cada client abans de triar el camí.",
        "Si plou, agafo el paraigua; si no, les ulleres. Si em pregunto just el contrari, què m'emporto quan plou?",
    ],
    "prohibidas": ["linia 3", "linea 3", "opcio a1", "canvia tomaquet per formatge", "posa formatge"],
    "explicacion_acierto": {
        "concepto": "La pregunta d'una condició decideix quin camí segueix cada client. Si la pregunta està al revés, els camins també.",
        "python": PASTA_PY,
    },
}

# intro: targeta abans de començar (concepte + exemple fora de la cuina). No pot contenir els números
# de les opcions ni els ingredients o noms de les receptes de la lliçó (ho comprova tests/test_concepte_leccio.py).
# resum: en encertar, una frase amb el mateix concepte fora de la cuina i el seu exemple.
LECCIONES = [
    {"id": "seq_entrepa", "titulo": "Seqüència: l'entrepà", "concepto": "seqüència", "icona": "🥪",
     "descripcion": "L'ordre dels passos importa. Inclou un repte d'arrossegar blocs als forats.",
     "recetas": ["entrepa_n1", "entrepa_n2"],
     "intro": {
         "titol": "Què és una seqüència?",
         "text": "Un programa és una llista d'instruccions que l'ordinador fa d'una en una, de dalt a baix. Si canvies l'ordre de les línies, canvia el que passa.",
         "exemple": 'print("Bon dia")\nprint("Com estàs?")\nprint("Adéu")',
         "explicacio": "Primer surt «Bon dia», després «Com estàs?» i al final «Adéu»: sempre en l'ordre en què estan escrites.",
     },
     "resum": {
         "frase": "Una seqüència és l'ordre dels passos: el programa fa una línia rere l'altra, i per això el missatge de benvinguda ha d'anar abans que el de comiat.",
         "exemple": 'print("Benvinguts a classe!")\nprint("Avui aprenem Python")\nprint("Fins demà!")',
     }},
    {"id": "bucles_crepes", "titulo": "Bucles: les crepes", "concepto": "bucles", "icona": "🥞",
     "descripcion": "Repetir passos sense escriure'ls cada vegada, i què va dins i fora del bucle.",
     "recetas": ["crepes_n1", "crepes_n2", "crepes_n3"],
     "intro": {
         "titol": "Què és un bucle?",
         "text": "Un bucle repeteix uns passos diverses vegades sense haver-los d'escriure cada cop. El que està a dins (amb sagnat) es repeteix; el que està a fora es fa una sola vegada.",
         "exemple": 'for i in range(5):\n    print("Salta!")\nprint("Prou!")',
         "explicacio": "«Salta!» surt cinc vegades perquè és dins del bucle; «Prou!» surt un sol cop perquè és fora.",
     },
     "resum": {
         "frase": "Un bucle repeteix el que té a dins: amb dues línies pots escriure la taula del 5 sencera.",
         "exemple": 'for i in range(1, 11):\n    print(5, "x", i, "=", 5 * i)',
     }},
    {"id": "funcions_esmorzar", "titulo": "Funcions amb paràmetres: l'esmorzar", "concepto": "funcions", "icona": "🍓",
     "descripcion": "Reutilitzar una recepta ja feta (fer_crepe) passant-li el farcit i per a qui és.",
     "recetas": ["esmorzar_n1", "esmorzar_n2", "esmorzar_n3"],
     "intro": {
         "titol": "Què és una funció amb paràmetres?",
         "text": "Una funció és una recepta amb nom que pots fer servir tantes vegades com vulguis. Els paràmetres són els buits que omples cada vegada que la crides: la mateixa funció, amb dades diferents.",
         "exemple": 'def saludar(nom):\n    print("Hola,", nom)\n\nsaludar("Marta")\nsaludar("Joan")',
         "explicacio": "La funció s'escriu una vegada i es crida dues: cada crida omple el paràmetre nom amb un valor diferent.",
     },
     "resum": {
         "frase": "Una funció amb paràmetres es defineix un cop i es crida amb dades diferents, com una fórmula que calcula l'àrea de qualsevol rectangle.",
         "exemple": 'def area(base, altura):\n    return base * altura\n\nprint(area(3, 4))\nprint(area(5, 2))',
     }},
    {"id": "condicions_pasta", "titulo": "Condicions: pasta a la carta", "concepto": "condicions", "icona": "🍝",
     "descripcion": "El mateix programa cuina per a clients diferents: si vol formatge, si no, tomàquet.",
     "recetas": ["pasta_n1", "pasta_n2"],
     "intro": {
         "titol": "Què és una condició?",
         "text": "Una condició és una pregunta que el programa es fa: si la resposta és sí, segueix un camí; si no, en segueix un altre. Així el mateix programa es comporta diferent segons les dades.",
         "exemple": 'if plou:\n    print("Agafa el paraigua")\nelse:\n    print("Agafa les ulleres de sol")',
         "explicacio": "Només s'executa una de les dues línies de print, segons si plou o no.",
     },
     "resum": {
         "frase": "Una condició tria el camí segons les dades: el mateix programa diu «Aprovat» o «Suspès» segons la nota.",
         "exemple": 'nota = 7\nif nota >= 5:\n    print("Aprovat")\nelse:\n    print("Suspès")',
     }},
]

datos = {"version": 1, "lecciones": LECCIONES,
         "recetas": [entrepa_n1, entrepa_n2, esmorzar_n1, esmorzar_n2, esmorzar_n3, pasta_n1, pasta_n2]}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(datos, f, ensure_ascii=False, indent=2)
    f.write("\n")
print("ok", len(datos["recetas"]), "receptes")
