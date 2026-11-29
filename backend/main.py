# Propietari: P2 — Muntatge de l'app (Secció 4). Congelat a l'hora 2.
"""Crea l'app, inicialitza la BD i munta routers i /static."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend import imagenes, routes_alumno, routes_api, routes_auth, routes_dev, routes_extra, routes_profesor
from backend.db import crear_tablas
from backend.routes_alumno import router as router_alumno
from backend.routes_api import router as router_api
from backend.routes_auth import router as router_auth
from backend.routes_extra import router as router_extra
from backend.routes_profesor import router as router_profesor

# Les claus (OPENAI_API_KEY, ELEVENLABS_API_KEY) viuen a .env i només es carreguen
# a l'entorn en temps d'execució (SPEC §1, regla 4). No sobreescriu l'entorn existent.
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """L'única crida a la BD des de main: crea les taules a l'arrencada."""
    crear_tablas()
    yield


app = FastAPI(title="Cuina de Codi", lifespan=lifespan)

# P3 crearà els fitxers dins static/; la carpeta pot no existir encara.
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# `img()` a les plantilles de tots els routers que en renderitzen.
imagenes.registrar(*(m.templates for m in (routes_alumno, routes_api, routes_auth, routes_dev, routes_extra, routes_profesor)
                     if hasattr(m, "templates")))

# Routers disponibles ara. Quan P3/P4 entreguin els seus, afegir aquí:
#   from backend.routes_alumno import router as router_alumno
#   from backend.routes_profesor import router as router_profesor
#   app.include_router(router_alumno)
#   app.include_router(router_profesor)
app.include_router(router_auth)
app.include_router(routes_dev.router)  # /dev/galeria, només amb DEBUG=1
app.include_router(router_api)
app.include_router(router_alumno)  # P3
app.include_router(router_profesor)  # P4
app.include_router(router_extra)  # v2.1: tutorial i veu