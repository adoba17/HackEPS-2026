# Propietari: P1 — ejecutar(), cargar_recetas(), cargar_catalogo(), obtener_receta() (SPEC §5.3, §5.6).
# També propietari de core/contenido/recetas.json i core/contenido/catalogo.json.
"""Motor de Cuina de Codi: càrrega de contingut, ajudants de vista i simulador."""

from __future__ import annotations

import copy
import json
import operator
from pathlib import Path

from core.models import Bloque, Estado, Frame, Receta, Regla, Resultado

CONTENIDO = Path(__file__).parent / "contenido"

# Camps que mai poden arribar a una plantilla d'alumne (SPEC §5.7).
_CAMPOS_PRIVADOS = ("reglas", "prohibidas", "pistas_fallback", "explicacion_acierto", "mensajes")


def _leer_json(nombre: str) -> dict:
    with open(CONTENIDO / nombre, encoding="utf-8") as f:
        return json.load(f)


def cargar_recetas() -> dict:
    """Retorna el fitxer recetas.json sencer: {"version", "recetas", "proximos_dias"}."""
    return _leer_json("recetas.json")


def cargar_catalogo() -> dict:
    """Retorna catalogo.json: {codi: {"nombre", "descripcion_profesor", "idea_pizarra", "receta_refuerzo"}}."""
    return _leer_json("catalogo.json")


def obtener_receta(receta_id: str) -> dict:
    """Retorna una còpia de la recepta amb aquest id. KeyError si no existeix."""
    for receta in cargar_recetas()["recetas"]:
        if receta["id"] == receta_id:
            return copy.deepcopy(receta)
    raise KeyError(receta_id)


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
    return pub


def _hueco_de(bloque: dict) -> str | None:
    for valor in bloque.get("args", {}).values():
        if isinstance(valor, str) and valor.startswith("@"):
            return valor[1:]
    return None


def aplanar(programa: list[dict]) -> list[dict]:
    """Programa en línies numerades (profunditat primer) per pintar-lo i traduir bloque_id a línia."""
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

    recorrer(programa, 0)
    return lineas


# --- Simulador (SPEC §5.3) -------------------------------------------------

MAX_VUELTAS = 10  # màxim de voltes d'un 'repetir' (SPEC §5.2)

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


def _contar_hojas(programa: list[Bloque]) -> int:
    """Execucions d'accions de fulla previstes (amb les repeticions)."""
    return sum(_veces(b) * _contar_hojas(b.hijos) if b.accion == "repetir" else 1 for b in programa)


def _ingredientes_de(programa: list[Bloque]) -> list[str]:
    noms: list[str] = []
    for b in programa:
        if b.accion == "anadir":
            noms.append(b.args["ingrediente"])
        noms.extend(_ingredientes_de(b.hijos))
    return noms


class _Simulacion:
    def __init__(self, receta: Receta, programa: list[Bloque]):
        self.receta = receta
        self.programa = programa
        noms = list(receta.ingredientes_requeridos)
        noms += _ingredientes_de(programa)
        noms += [r.si.campo[4:] for r in receta.reglas if r.si.campo.startswith("ing:")]
        self.estado = Estado(ing={n: 0 for n in dict.fromkeys(noms)})
        self.frames: list[Frame] = []
        self.total = _contar_hojas(programa)
        self.ejecutadas = 0

    # Camps que poden aparèixer a 'si.campo'.
    def _valor(self, campo: str, incluir_actual: bool):
        e = self.estado
        if campo.startswith("ing:"):
            return e.ing.get(campo[4:], 0)
        if campo == "pasos_restantes":
            return self.total - self.ejecutadas - (1 if incluir_actual else 0)
        if campo == "ingredientes_faltan":
            return sum(max(0, q - e.ing.get(n, 0)) for n, q in self.receta.ingredientes_requeridos.items())
        if campo in ("vueltas", "temperatura", "servido"):
            return getattr(e, campo)
        raise ValueError(f"camp de regla desconegut: {campo}")

    def _cumple(self, regla: Regla, incluir_actual: bool) -> bool:
        return _OPS[regla.si.op](self._valor(regla.si.campo, incluir_actual), regla.si.valor)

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
            if regla.cuando == "paso" and regla.accion == b.accion and self._cumple(regla, incluir_actual=True):
                raise _Fin(regla.resultado, regla.concepto_erroneo, b.id)

        e = self.estado
        if b.accion == "anadir":
            nom = b.args["ingrediente"]
            e.ing[nom] = e.ing.get(nom, 0) + int(b.args["cantidad"])
        elif b.accion == "remover":
            e.vueltas += 1
        elif b.accion == "calentar":
            e.temperatura = int(b.args["grados"])
        elif b.accion == "servir":
            e.servido = True

        self.ejecutadas += 1
        self.frames.append(Frame(
            i=len(self.frames), bloque_id=b.id, texto=b.texto, iteracion=iteracion,
            estado=e.model_copy(deep=True), olla=self._olla(),
        ))

        if b.accion == "servir":
            for regla in self.receta.reglas:
                if regla.cuando == "final" and self._cumple(regla, incluir_actual=False):
                    raise _Fin(regla.resultado, regla.concepto_erroneo, regla.culpable)
            raise _Fin("perfecto")

    def _bloques(self, bloques: list[Bloque], iteracion: int | None) -> None:
        for b in bloques:
            if b.accion == "repetir":
                for n in range(1, _veces(b) + 1):
                    self._bloques(b.hijos, n)
            else:
                self._hoja(b, iteracion)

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


def _sustituir(programa: list[Bloque], valores: dict[str, int]) -> list[Bloque]:
    nuevo = []
    for b in programa:
        args = {k: valores[v[1:]] if isinstance(v, str) and v.startswith("@") else v for k, v in b.args.items()}
        nuevo.append(b.model_copy(update={"args": args, "hijos": _sustituir(b.hijos, valores)}))
    return nuevo


def _programa_completar(rec: Receta, respuesta: dict) -> list[Bloque]:
    elegidos = respuesta.get("huecos")
    if not isinstance(elegidos, dict):
        raise ValueError("falta 'huecos' a la resposta")
    valores: dict[str, int] = {}
    for nombre, hueco in (rec.huecos or {}).items():
        if nombre not in elegidos:
            raise ValueError(f"falta el forat {nombre}")
        valor = elegidos[nombre]
        try:
            valor = int(valor) if not isinstance(valor, bool) else valor
        except (TypeError, ValueError):
            raise ValueError(f"{nombre}: valor no vàlid {valor!r}") from None
        if valor not in [o.valor for o in hueco.opciones]:
            raise ValueError(f"{nombre}: {valor!r} no és cap de les opcions")
        valores[nombre] = valor
    return _sustituir(rec.programa, valores)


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
            concepto_forzado = arreglo.concepto_erroneo if linea_ok else "DENTRO_FUERA_BUCLE"
            concepto_forzado = concepto_forzado or "DESPISTE"

    sim = _Simulacion(rec, programa)
    fin = sim.correr()
    if sim.frames:  # l'últim frame mostra el plat final (o l'aturada)
        sim.frames[-1].olla = fin.resultado
    ok = fin.resultado == "perfecto"
    concepto = fin.concepto
    if concepto_forzado and not ok:
        concepto = concepto_forzado

    return Resultado(
        ok=ok,
        resultado=fin.resultado,
        concepto_erroneo=None if ok else concepto,
        linea_error=None if ok else fin.linea,
        mensaje=rec.mensajes.get(fin.resultado, ""),
        frames=sim.frames,
        explicacion_acierto=rec.explicacion_acierto if ok else None,
    ).model_dump()
