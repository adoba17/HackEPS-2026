"""Imatges opcionals de les plantilles: global Jinja `img()`.

`img("carpeta/nom.png")` torna l'URL local o `None` si el fitxer no existeix.
Les plantilles conserven el dibuix SVG, l'emoji o el fons CSS quan no hi ha imatge.
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment

BASE_DIR = Path(__file__).resolve().parent.parent
IMAGES_DIR = BASE_DIR / "static" / "img"
URL_BASE = "/static/img/"


def url_imagen(nombre: str) -> str | None:
    """URL d'una imatge de `static/img`, o `None` si no hi és o és fora de la carpeta."""
    relativo = Path(str(nombre))
    if relativo.is_absolute() or ".." in relativo.parts:
        return None
    if not (IMAGES_DIR / relativo).is_file():
        return None
    return URL_BASE + relativo.as_posix()


def registrar(*entornos: Environment | object) -> None:
    """Afegeix `img()` a cada entorn de plantilles (accepta `Jinja2Templates`)."""
    for entorno in entornos:
        if entorno is None:
            continue
        env = getattr(entorno, "env", entorno)
        if isinstance(env, Environment):
            env.globals.setdefault("img", url_imagen)
