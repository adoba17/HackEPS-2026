"""Imatges opcionals de static/img: les plantilles les fan servir només si el fitxer existeix.

A les plantilles és el global `img("carpeta/nom.png")`: torna la URL o None, i amb
None es manté el dibuix de sempre (SVG, emoji o fons CSS).
"""

from __future__ import annotations

from pathlib import Path

CARPETA = Path(__file__).resolve().parent.parent / "static" / "img"


def url_img(ruta: str) -> str | None:
    return f"/static/img/{ruta}" if (CARPETA / ruta).is_file() else None


def registrar(*plantillas) -> None:
    """Afegeix `img` als entorns Jinja de cada Jinja2Templates."""
    for p in plantillas:
        p.env.globals["img"] = url_img
