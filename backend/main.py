"""Crea l'app, inicialitza la BD i munta routers i /static."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend import imagenes, routes_alumno, routes_api, routes_auth, routes_extra, routes_profesor
from backend.db import crear_tablas
from backend.routes_alumno import router as router_alumno
from backend.routes_api import router as router_api
from backend.routes_auth import router as router_auth
from backend.routes_extra import router as router_extra
from backend.routes_profesor import router as router_profesor

# Les claus d'IA i de veu es llegeixen de l'entorn en temps d'execució i només
# quan cal. `load_dotenv()` no sobreescriu les variables que ja hi ha.
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """L'única crida a la BD des de main: crea les taules a l'arrencada."""
    crear_tablas()
    yield


app = FastAPI(title="Cuina de Codi", lifespan=lifespan)

# HTMX, CSS, JS i imatges serveixen des del mateix servidor, sense CDNs.
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# `img()` és un global de les plantilles que renderitzen els routers.
imagenes.registrar(*(m.templates for m in (routes_alumno, routes_api, routes_auth, routes_extra, routes_profesor)
                     if hasattr(m, "templates")))

app.include_router(router_auth)
app.include_router(router_api)
app.include_router(router_alumno)
app.include_router(router_profesor)
app.include_router(router_extra)  # tutorial i veu del xef
