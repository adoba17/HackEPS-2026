# Propietari: P1 — ejecutar(), cargar_recetas(), cargar_catalogo(), obtener_receta() (SPEC §5.3, §5.6).
# També propietari de core/contenido/recetas.json, catalogo.json i (v2.1) lecciones.json.
"""Motor de Cuina de Codi: càrrega de contingut, ajudants de vista i simulador.

v2.1 (SPEC §5.9): lliçons (lecciones.json), funcions amb paràmetres
(`funcion` + `llamar`), `emplatar`, condicions (`si` / `sino`), programes que es
cuinen per a cada client (`clientes`) i el tipus `encaixar` (arrossegar blocs a
forats). El motor continua sense tocar BD ni xarxa i és determinista.
"""

from __future__ import annotations

import copy
import json
import operator
from pathlib import Path
from typing import Callable

from core.models import Bloque, Estado, Frame, Receta, Regla, Resultado

CONTENIDO = Path(__file__).parent / "contenido"

# Camps que mai poden arribar a una plantilla d'alumne (SPEC §5.7).
# ingredientes_requeridos: a 'encaixar' diria quines peces sobren.
_CAMPOS_PRIVADOS = ("reglas", "prohibidas", "pistas_fallback", "explicacion_acierto", "mensajes",
                    "ingredientes_requeridos")

# Tipus de plat que es dibuixa per a cada recepta (camp "plato", SPEC §5.2 i §5.9).
PLATOS = ("crepes", "batut", "entrepa", "torrades", "pasta", "sopa", "pa", "galetes", "pizza",
          "amanida", "gelat", "generic")

# Proveïdors externs de receptes (p. ex. classes adaptades que el backend desa a la BD).
# Cada proveïdor rep un id i retorna la recepta (dict) o None. El motor no sap d'on surten.
_PROVEEDORES: list[Callable[[str], dict | None]] = []


def _leer_json(nombre: str) -> dict:
    with open(CONTENIDO / nombre, encoding="utf-8") as f:
        return json.load(f)


def cargar_recetas() -> dict:
    """Retorna el fitxer recetas.json sencer: {"version", "recetas", "proximos_dias"}."""
    return _leer_json("recetas.json")


def cargar_catalogo() -> dict:
    """Retorna catalogo.json: {codi: {"nombre", "descripcion_profesor", "idea_pizarra", "receta_refuerzo"}}."""
    return _leer_json("catalogo.json")


def cargar_lecciones() -> dict:
    """Retorna lecciones.json: {"version", "lecciones": [...], "recetas": [...]} (v2.1)."""
    return _leer_json("lecciones.json")


def plato_de(receta: dict) -> str:
    """El plat que es dibuixa per a la recepta. Mai un altre plat per defecte: 'generic'."""
    plato = receta.get("plato")
    return plato if plato in PLATOS else "generic"


def registrar_proveedor(proveedor: Callable[[str], dict | None]) -> None:
    """Afegeix una font de receptes externa (idempotent)."""
    if proveedor not in _PROVEEDORES:
        _PROVEEDORES.append(proveedor)


def todas_las_recetas() -> list[dict]:
    """Receptes de recetas.json i de lecciones.json (no inclou les dels proveïdors)."""
    return cargar_recetas()["recetas"] + cargar_lecciones()["recetas"]


def obtener_receta(receta_id: str) -> dict:
    """Retorna una còpia de la recepta amb aquest id. KeyError si no existeix."""
    for receta in todas_las_recetas():
        if receta["id"] == receta_id:
            return copy.deepcopy(receta)
    for proveedor in _PROVEEDORES:
        receta = proveedor(receta_id)
        if receta is not None:
            return copy.deepcopy(receta)
    raise KeyError(receta_id)


# --- Lliçons (v2.1) ---------------------------------------------------------

def obtener_leccion(leccion_id: str) -> dict:
    """Lliçó per id. KeyError si no existeix."""
    for leccion in cargar_lecciones()["lecciones"]:
        if leccion["id"] == leccion_id:
            return copy.deepcopy(leccion)
    raise KeyError(leccion_id)


def leccion_de_receta(receta_id: str) -> dict | None:
    """La lliçó que conté aquesta recepta, o None (reforços, classes adaptades)."""
    for leccion in cargar_lecciones()["lecciones"]:
        if receta_id in leccion["recetas"]:
            return copy.deepcopy(leccion)
    return None


def siguiente_receta(receta_id: str) -> str | None:
    """Nivell següent dins la mateixa lliçó, o None si és l'últim."""
    leccion = leccion_de_receta(receta_id)
    if leccion is None:
        return None
    recetas = leccion["recetas"]
    i = recetas.index(receta_id)
    return recetas[i + 1] if i + 1 < len(recetas) else None


# --- Ajudants de vista (SPEC §5.7) ------------------------------------------

def _bloque_publico(bloque: dict) -> dict:
    """Bloc per arrossegar: els args només repeteixen el que ja diu el text (no hi ha solució)."""
    return {k: bloque[k] for k in ("id", "accion", "texto", "args") if k in bloque}


def receta_publica(receta: dict) -> dict:
    """Còpia de la recepta sense cap dada que reveli la solució (SPEC §5.7)."""
    pub = copy.deepcopy(receta)
    for campo in _CAMPOS_PRIVADOS:
        pub.pop(campo, None)
    if "huecos" in pub:
        pub["huecos"] = {
            h: {"opciones": [{"valor": o["valor"]} for o in datos.get("opciones", [])]}
            for h, datos in pub["huecos"].items()
        }
    if "depurar" in pub:
        pub["depurar"] = {
            "arreglos": [{"id": a["id"], "texto": a["texto"]} for a in pub["depurar"].get("arreglos", [])]
        }
    if pub.get("piezas") is not None:
        pub["piezas"] = [_bloque_publico(p) for p in pub["piezas"]]
    if pub.get("clientes") is not None:
        pub["clientes"] = [{"nom": c.get("nom"), "vol": c.get("vol")} for c in pub["clientes"]]
    return pub


def _hueco_en(valor) -> str | None:
    if isinstance(valor, str) and valor.startswith("@H"):
        return valor[1:]
    if isinstance(valor, dict):
        return next((h for h in map(_hueco_en, valor.values()) if h), None)
    return None


def _hueco_de(bloque: dict) -> str | None:
    if bloque.get("accion") == "hueco":
        return bloque.get("args", {}).get("hueco")
    return _hueco_en(bloque.get("args", {}))


def aplanar(programa: list[dict]) -> list[dict]:
    """Programa en línies numerades (profunditat primer) per pintar-lo i traduir bloque_id a línia.

    Un bloc 'si' amb branca 'sino' afegeix una línia "Si no:" (bloque_id '<id>__sino').
    """
    lineas: list[dict] = []

    def recorrer(bloques: list[dict], sangria: int) -> None:
        for b in bloques:
            lineas.append({
                "numero": len(lineas) + 1,
                "bloque_id": b["id"],
                "texto": b["texto"],
                "sangria": sangria,
                "hueco": _hueco_de(b),
            })
            recorrer(b.get("hijos", []), sangria + 1)
            if b.get("sino"):
                lineas.append({
                    "numero": len(lineas) + 1,
                    "bloque_id": f"{b['id']}__sino",
                    "texto": "Si no:",
                    "sangria": sangria,
                    "hueco": None,
                })
                recorrer(b["sino"], sangria + 1)

    recorrer(programa, 0)
    return lineas


# --- Simulador (SPEC §5.3) -------------------------------------------------

MAX_VUELTAS = 10  # màxim de voltes d'un 'repetir' (SPEC §5.2)
MAX_LLAMADAS = 20  # protecció contra recursió infinita

_OPS = {
    "<": operator.lt, "<=": operator.le, ">": operator.gt,
    ">=": operator.ge, "==": operator.eq, "!=": operator.ne,
}


class _Fin(Exception):
    """Atura la simulació amb un resultat (None = perfecto)."""

    def __init__(self, resultado: str, concepto: str | None = None, linea: str | None = None):
        super().__init__(resultado)
        self.resultado = resultado
        self.concepto = concepto
        self.linea = linea


def _veces(bloque: Bloque) -> int:
    veces = bloque.args.get("veces", 0)
    if not isinstance(veces, int) or isinstance(veces, bool):
        raise ValueError(f"{bloque.id}: 'veces' no resolt ({veces!r})")
    return min(max(veces, 0), MAX_VUELTAS)


def _sustituir_bloques(programa: list[Bloque], valores: dict) -> list[Bloque]:
    """Substitueix '@nom' als args (forats i paràmetres) i '{nom}' als textos."""
    def valor(v):
        if isinstance(v, str) and v.startswith("@") and v[1:] in valores:
            return valores[v[1:]]
        if isinstance(v, dict):  # p. ex. la condició d'un bloc 'si'
            return {k: valor(x) for k, x in v.items()}
        return v

    nuevo = []
    for b in programa:
        args = {k: valor(v) for k, v in b.args.items()}
        texto = b.texto
        for nombre, sustituto in valores.items():
            texto = texto.replace("{" + nombre + "}", str(sustituto))
        nuevo.append(b.model_copy(update={
            "args": args, "texto": texto,
            "hijos": _sustituir_bloques(b.hijos, valores),
            "sino": _sustituir_bloques(b.sino, valores),
        }))
    return nuevo


def _funciones_de(programa: list[Bloque]) -> dict[str, Bloque]:
    return {b.args.get("nombre"): b for b in programa if b.accion == "funcion"}


def _contar_hojas(programa: list[Bloque], funciones: dict[str, Bloque] | None = None, profundidad: int = 0) -> int:
    """Execucions d'accions de fulla previstes (amb repeticions i crides)."""
    funciones = funciones if funciones is not None else _funciones_de(programa)
    total = 0
    for b in programa:
        if b.accion == "repetir":
            total += _veces(b) * _contar_hojas(b.hijos, funciones, profundidad)
        elif b.accion == "funcion":
            continue
        elif b.accion == "llamar":
            cuerpo = funciones.get(b.args.get("funcion"))
            if cuerpo is not None and profundidad < MAX_LLAMADAS:
                total += _contar_hojas(cuerpo.hijos, funciones, profundidad + 1)
        elif b.accion == "si":
            total += max(_contar_hojas(b.hijos, funciones, profundidad), _contar_hojas(b.sino, funciones, profundidad))
        elif b.accion == "hueco":
            continue
        else:
            total += 1
    return total


def _ingredientes_de(programa: list[Bloque]) -> list[str]:
    noms: list[str] = []
    for b in programa:
        if b.accion == "anadir":
            nom = b.args["ingrediente"]
            if not (isinstance(nom, str) and nom.startswith("@")):
                noms.append(nom)
        noms.extend(_ingredientes_de(b.hijos))
        noms.extend(_ingredientes_de(b.sino))
    return noms


class _Simulacion:
    def __init__(self, receta: Receta, programa: list[Bloque], cliente: dict | None = None,
                 frames: list[Frame] | None = None):
        self.receta = receta
        self.programa = programa
        self.cliente = cliente
        noms = list(receta.ingredientes_requeridos)
        noms += _ingredientes_de(programa)
        noms += [r.si.campo[4:] for r in receta.reglas if r.si.campo.startswith("ing:")]
        self.estado = Estado(ing={n: 0 for n in dict.fromkeys(noms)},
                             cliente=(cliente or {}).get("nom"))
        self.frames: list[Frame] = frames if frames is not None else []
        self.funciones: dict[str, Bloque] = {}
        self.total = _contar_hojas(programa)
        self.ejecutadas = 0
        self.llamadas = 0

    # Camps que poden aparèixer a 'si.campo' (regles i condicions).
    def _valor(self, campo: str, incluir_actual: bool):
        e = self.estado
        if campo.startswith("ing:"):
            return e.ing.get(campo[4:], 0)
        if campo.startswith("plat:"):
            return e.platos.get(campo[5:], 0)
        if campo.startswith("cliente:"):
            return (self.cliente or {}).get(campo[8:])
        if campo == "plat_esperado":
            return e.platos.get((self.cliente or {}).get("espera", ""), 0)
        if campo == "platos_total":
            return sum(e.platos.values())
        if campo == "pasos_restantes":
            return self.total - self.ejecutadas - (1 if incluir_actual else 0)
        if campo == "ingredientes_faltan":
            return sum(max(0, q - e.ing.get(n, 0)) for n, q in self.receta.ingredientes_requeridos.items())
        if campo in ("vueltas", "temperatura", "servido"):
            return getattr(e, campo)
        raise ValueError(f"camp de regla desconegut: {campo}")

    def _cumple(self, campo: str, op: str, valor, incluir_actual: bool) -> bool:
        actual = self._valor(campo, incluir_actual)
        try:
            return _OPS[op](actual, valor)
        except TypeError:
            return False

    def _cumple_regla(self, regla: Regla, incluir_actual: bool) -> bool:
        return self._cumple(regla.si.campo, regla.si.op, regla.si.valor, incluir_actual)

    def _olla(self) -> str:
        e = self.estado
        if e.temperatura > 0:
            return "cocinando"
        if e.vueltas > 0:
            return "mezclando"
        if any(v > 0 for v in e.ing.values()):
            return "ingredientes"
        return "vacia"

    def _hoja(self, b: Bloque, iteracion: int | None) -> None:
        for regla in self.receta.reglas:
            if (regla.cuando == "paso" and regla.accion in (None, b.accion)
                    and (regla.accion is not None or regla.bloque is not None)
                    and regla.bloque in (None, b.id)
                    and self._cumple_regla(regla, incluir_actual=True)):
                raise _Fin(regla.resultado, regla.concepto_erroneo, b.id)

        e = self.estado
        if b.accion == "anadir":
            nom = b.args["ingrediente"]
            e.ing[nom] = e.ing.get(nom, 0) + int(b.args["cantidad"])
        elif b.accion == "remover":
            e.vueltas += 1
        elif b.accion == "calentar":
            e.temperatura = int(b.args["grados"])
        elif b.accion == "emplatar":
            plat = b.args.get("plat", "plat")
            amb = b.args.get("amb")
            clau = f"{plat}_{amb}" if amb else plat
            if b.args.get("per"):  # per a qui és el plat (p. ex. "Laia:crepe_maduixa")
                clau = f"{b.args['per']}:{clau}"
            e.platos[clau] = e.platos.get(clau, 0) + 1
        elif b.accion == "servir":
            e.servido = True

        self.ejecutadas += 1
        self.frames.append(Frame(
            i=len(self.frames), bloque_id=b.id, texto=b.texto, iteracion=iteracion,
            estado=e.model_copy(deep=True), olla=self._olla(), cliente=e.cliente,
        ))

        if b.accion == "servir":
            for regla in self.receta.reglas:
                if regla.cuando == "final" and self._cumple_regla(regla, incluir_actual=False):
                    raise _Fin(regla.resultado, regla.concepto_erroneo, regla.culpable)
            raise _Fin("perfecto")

    def _bloques(self, bloques: list[Bloque], iteracion: int | None) -> None:
        for b in bloques:
            if b.accion == "repetir":
                for n in range(1, _veces(b) + 1):
                    self._bloques(b.hijos, n)
            elif b.accion == "funcion":
                self.funciones[b.args.get("nombre")] = b
            elif b.accion == "llamar":
                self._llamar(b, iteracion)
            elif b.accion == "si":
                cond = b.args.get("condicion") or {}
                rama = b.hijos if self._cumple(cond.get("campo", ""), cond.get("op", "=="),
                                                cond.get("valor"), incluir_actual=False) else b.sino
                self._bloques(rama, iteracion)
            elif b.accion == "hueco":
                raise ValueError(f"{b.id}: forat sense omplir")
            else:
                self._hoja(b, iteracion)

    def _llamar(self, b: Bloque, iteracion: int | None) -> None:
        nombre = b.args.get("funcion")
        funcion = self.funciones.get(nombre)
        if funcion is None:
            raise _Fin("incompleto", "PASO_OLVIDADO", b.id)
        self.llamadas += 1
        if self.llamadas > MAX_LLAMADAS:
            raise ValueError("massa crides a funcions")
        parametros = funcion.args.get("parametros", [])
        valores = {p: b.args.get(p) for p in parametros}
        self._bloques(_sustituir_bloques(funcion.hijos, valores), iteracion)

    def correr(self) -> _Fin:
        try:
            self._bloques(self.programa, None)
        except _Fin as fin:
            return fin
        return _Fin("incompleto", "PASO_OLVIDADO", None)


def _programa_ordenar(rec: Receta, respuesta: dict) -> list[Bloque]:
    orden = respuesta.get("orden")
    por_id = {b.id: b for b in rec.programa}
    if not isinstance(orden, list) or len(orden) != len(por_id) or set(orden) != set(por_id):
        raise ValueError(f"'orden' ha de ser una permutació de {list(por_id)}")
    return [por_id[i] for i in orden]


def _sustituir(programa: list[Bloque], valores: dict) -> list[Bloque]:
    return _sustituir_bloques(programa, valores)


def _programa_completar(rec: Receta, respuesta: dict) -> list[Bloque]:
    elegidos = respuesta.get("huecos")
    if not isinstance(elegidos, dict):
        raise ValueError("falta 'huecos' a la resposta")
    valores: dict = {}
    for nombre, hueco in (rec.huecos or {}).items():
        if nombre not in elegidos:
            raise ValueError(f"falta el forat {nombre}")
        valor = elegidos[nombre]
        posibles = [o.valor for o in hueco.opciones]
        if valor not in posibles:
            # El formulari pot enviar "3" per a l'opció 3 (o 3 per a "3").
            candidato = next((p for p in posibles if str(p) == str(valor)), None)
            if candidato is None or isinstance(valor, bool):
                raise ValueError(f"{nombre}: {valor!r} no és cap de les opcions")
            valor = candidato
        valores[nombre] = valor
    return _sustituir(rec.programa, valores)


def _huecos_de(programa: list[Bloque]) -> list[str]:
    noms: list[str] = []
    for b in programa:
        if b.accion == "hueco":
            noms.append(b.args.get("hueco"))
        noms += _huecos_de(b.hijos) + _huecos_de(b.sino)
    return noms


def _encajar(programa: list[Bloque], eleccion: dict[str, Bloque]) -> list[Bloque]:
    nuevo = []
    for b in programa:
        if b.accion == "hueco":
            nuevo.append(eleccion[b.args.get("hueco")])
        else:
            nuevo.append(b.model_copy(update={"hijos": _encajar(b.hijos, eleccion),
                                              "sino": _encajar(b.sino, eleccion)}))
    return nuevo


def _programa_encaixar(rec: Receta, respuesta: dict) -> list[Bloque]:
    elegidos = respuesta.get("encaixar")
    if not isinstance(elegidos, dict):
        raise ValueError("falta 'encaixar' a la resposta")
    forats = _huecos_de(rec.programa)
    piezas = {p.id: p for p in rec.piezas or []}
    if set(elegidos) != set(forats):
        raise ValueError(f"cal omplir els forats {forats}")
    if len(set(elegidos.values())) != len(elegidos):
        raise ValueError("cada bloc només es pot fer servir una vegada")
    if any(v not in piezas for v in elegidos.values()):
        raise ValueError("bloc desconegut")
    return _encajar(rec.programa, {h: piezas[p] for h, p in elegidos.items()})


def _usa_platos(rec: Receta) -> bool:
    def recorrer(bloques: list[Bloque]) -> bool:
        return any(b.accion in ("emplatar", "funcion", "llamar") or recorrer(b.hijos) or recorrer(b.sino)
                   for b in bloques)
    return bool(rec.clientes) or recorrer(rec.programa) or recorrer(rec.piezas or [])


def _simular(rec: Receta, programa: list[Bloque]) -> tuple[_Fin, list[Frame]]:
    """Simula el programa, un cop per client si la recepta en té (s'atura al primer que falla)."""
    if not rec.clientes:
        sim = _Simulacion(rec, programa)
        return sim.correr(), sim.frames
    frames: list[Frame] = []
    fin = _Fin("perfecto")
    for cliente in rec.clientes:
        sim = _Simulacion(rec, programa, cliente, frames)
        fin = sim.correr()
        if fin.resultado != "perfecto":
            break
    return fin, frames


def ejecutar(receta: dict, respuesta: dict) -> dict:
    """Simula la recepta amb la resposta de l'alumne i aplica les regles (SPEC §5.3).

    Determinista; no toca BD ni xarxa. ValueError si la resposta no és vàlida.
    """
    rec = Receta.model_validate(receta)
    concepto_forzado: str | None = None

    if rec.tipo == "ordenar":
        programa = _programa_ordenar(rec, respuesta)
    elif rec.tipo == "completar":
        programa = _programa_completar(rec, respuesta)
    elif rec.tipo == "encaixar":
        programa = _programa_encaixar(rec, respuesta)
    else:  # depurar
        dep = rec.depurar
        if dep is None:
            raise ValueError(f"{rec.id}: falta la secció 'depurar'")
        linea_ok = respuesta.get("linea") == dep.linea_erronea
        arreglo = next((a for a in dep.arreglos if a.id == respuesta.get("arreglo")), None)
        if linea_ok and arreglo is None:
            raise ValueError(f"arranjament desconegut: {respuesta.get('arreglo')!r}")
        if linea_ok and arreglo.correcto:
            programa = dep.programa_corregido
        else:
            programa = rec.programa
            concepto_forzado = arreglo.concepto_erroneo if linea_ok else dep.concepto_linea
            concepto_forzado = concepto_forzado or "DESPISTE"

    fin, frames = _simular(rec, programa)
    if frames:  # l'últim frame mostra el plat final (o l'aturada)
        frames[-1].olla = fin.resultado
    ok = fin.resultado == "perfecto"
    concepto = fin.concepto
    if concepto_forzado and not ok:
        concepto = concepto_forzado

    salida = Resultado(
        ok=ok,
        resultado=fin.resultado,
        concepto_erroneo=None if ok else concepto,
        linea_error=None if ok else fin.linea,
        mensaje=rec.mensajes.get(fin.resultado, ""),
        frames=frames,
        explicacion_acierto=rec.explicacion_acierto if ok else None,
    ).model_dump()

    # Forma exacta de la SPEC §5.3: els camps nous només hi són si la recepta els fa servir.
    usa_platos, usa_clientes = _usa_platos(rec), bool(rec.clientes)
    for frame in salida["frames"]:
        if not usa_clientes:
            frame.pop("cliente", None)
            frame["estado"].pop("cliente", None)
        if not usa_platos:
            frame["estado"].pop("platos", None)
    return salida
