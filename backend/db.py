# Propietari: P2 — sqlite3 + creació de taules (SPEC §5.1).
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "cuina.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
  id INTEGER PRIMARY KEY, nombre TEXT NOT NULL,
  rol TEXT NOT NULL CHECK (rol IN ('alumno','profesor')),
  class_code TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intentos (
  id INTEGER PRIMARY KEY, alumno_id INTEGER NOT NULL REFERENCES usuarios(id),
  receta_id TEXT NOT NULL, nivel INTEGER NOT NULL,
  respuesta_json TEXT NOT NULL,
  correcto INTEGER NOT NULL,
  resultado TEXT NOT NULL,
  concepto_erroneo TEXT,
  linea_error TEXT,
  pistas_usadas INTEGER NOT NULL DEFAULT 0,
  segundos INTEGER,
  creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS pistas (
  id INTEGER PRIMARY KEY, intento_id INTEGER NOT NULL REFERENCES intentos(id),
  nivel INTEGER NOT NULL, texto TEXT NOT NULL, origen TEXT NOT NULL,
  creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS asignaciones (
  id INTEGER PRIMARY KEY, alumno_id INTEGER NOT NULL REFERENCES usuarios(id),
  receta_id TEXT NOT NULL,
  origen TEXT NOT NULL CHECK (origen IN ('ia_aceptada','profesor')),
  activa INTEGER NOT NULL DEFAULT 1,
  creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def conectar() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def crear_tablas() -> None:
    with conectar() as conn:
        conn.executescript(ESQUEMA)
