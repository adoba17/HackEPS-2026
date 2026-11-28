# Propietari: P2 — NOMÉS crea l'app, munta routers i /static. Congelat a l'hora 2.
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend import db, routes_alumno, routes_api, routes_auth, routes_profesor

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.crear_tablas()
    yield


app = FastAPI(title="Cuina de Codi", lifespan=lifespan)

app.include_router(routes_auth.router)
app.include_router(routes_api.router)
app.include_router(routes_alumno.router)
app.include_router(routes_profesor.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
