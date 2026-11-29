# Propietari: P1 — models Pydantic: Bloque, Receta, Regla, Frame, Resultado (SPEC §5.2-5.3).
"""Models del contingut (receptes) i de la sortida del motor."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Operador = Literal["<", "<=", ">", ">=", "==", "!="]
Accion = Literal[
    "anadir", "remover", "calentar", "repetir", "servir",
    # v2.1 (lliçons noves): funcions amb paràmetres, condicions i forats per arrossegar.
    "funcion", "llamar", "emplatar", "si", "hueco",
]


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


# --- Contingut (recetas.json, SPEC §5.2) -----------------------------------

class Bloque(_Base):
    id: str
    accion: Accion
    args: dict[str, Any] = Field(default_factory=dict)
    texto: str
    hijos: list[Bloque] = Field(default_factory=list)
    sino: list[Bloque] = Field(default_factory=list)  # branca "si no" d'un bloc 'si'


class Condicion(_Base):
    campo: str
    op: Operador
    valor: int | bool | str


class Regla(_Base):
    cuando: Literal["paso", "final"]
    accion: str | None = None
    si: Condicion
    resultado: str
    concepto_erroneo: str
    culpable: str | None = None
    bloque: str | None = None  # 'paso': només s'avalua abans d'aquest bloc concret


class Opcion(_Base):
    valor: int | str
    correcto: bool = False
    concepto_erroneo: str | None = None


class Hueco(_Base):
    opciones: list[Opcion]


class Arreglo(_Base):
    id: str
    texto: str
    correcto: bool = False
    concepto_erroneo: str | None = None


class Depurar(_Base):
    linea_erronea: str
    arreglos: list[Arreglo]
    programa_corregido: list[Bloque]
    concepto_linea: str = "DENTRO_FUERA_BUCLE"  # concepte si l'alumne marca una línia equivocada


class ExplicacionAcierto(_Base):
    concepto: str
    python: str


class Receta(_Base):
    id: str
    dia: int
    nivel: int
    concepto: str
    titulo: str
    enunciado: str
    tipo: Literal["ordenar", "completar", "depurar", "encaixar"]
    ingredientes_requeridos: dict[str, int] = Field(default_factory=dict)
    programa: list[Bloque]
    huecos: dict[str, Hueco] | None = None
    orden_inicial: list[str] | None = None
    depurar: Depurar | None = None
    piezas: list[Bloque] | None = None  # 'encaixar': blocs per arrossegar als forats
    clientes: list[dict[str, Any]] | None = None  # el programa es cuina per a cada client
    reglas: list[Regla] = Field(default_factory=list)
    mensajes: dict[str, str] = Field(default_factory=dict)
    pistas_fallback: list[str] = Field(default_factory=list)
    prohibidas: list[str] = Field(default_factory=list)
    explicacion_acierto: ExplicacionAcierto | None = None


# --- Sortida del motor (SPEC §5.3) -----------------------------------------

class Estado(_Base):
    ing: dict[str, int]
    vueltas: int = 0
    temperatura: int = 0
    servido: bool = False
    platos: dict[str, int] = Field(default_factory=dict)
    cliente: str | None = None


class Frame(_Base):
    i: int
    bloque_id: str
    texto: str
    iteracion: int | None
    estado: Estado
    olla: str
    cliente: str | None = None


class Resultado(_Base):
    ok: bool
    resultado: str
    concepto_erroneo: str | None
    linea_error: str | None
    mensaje: str
    frames: list[Frame]
    explicacion_acierto: ExplicacionAcierto | None
