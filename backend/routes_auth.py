# Propietari: P2 — Rutes d'autenticació i cookies (Secció 5.5 i 5.7).
"""GET / i POST /login. Les cookies no estan signades (seguretat de demo)."""

from __future__ import annotations

from html import escape
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from backend.db import obtener_o_crear_usuario, obtener_usuario_por_id

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
LOGIN_TEMPLATE = TEMPLATES_DIR / "login.html"

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def usuario_desde_cookies(request: Request) -> dict | None:
    """Retorna l'usuari de la cookie user_id, o None si no hi ha sessió."""
    user_id = request.cookies.get("user_id")
    if not user_id:
        return None
    return obtener_usuario_por_id(user_id)


def _destino(role: str) -> str:
    return "/profesor" if role == "profesor" else "/alumno"


def _login_fallback(error: str | None) -> str:
    """Formulari mínim mentre P3 no entrega templates/login.html."""
    aviso = f'<p class="error">{escape(error)}</p>' if error else ""
    return f"""<!doctype html>
<html lang="ca">
<head><meta charset="utf-8"><title>Cuina de Codi</title></head>
<body>
<h1>Cuina de Codi</h1>
{aviso}
<form method="post" action="/login">
  <label>Nom <input name="nombre" required></label>
  <label>Codi de classe <input name="class_code" required></label>
  <label>Rol <select name="rol"><option value="alumno">alumno</option><option value="profesor">profesor</option></select></label>
  <button type="submit">Entrar</button>
</form>
</body>
</html>"""


def _render_login(request: Request, error: str | None) -> Response:
    """Fa servir la plantilla de P3 si ja existeix; si no, el formulari temporal."""
    if LOGIN_TEMPLATE.exists():
        return templates.TemplateResponse(
            request=request, name="login.html", context={"error": error}
        )
    return HTMLResponse(_login_fallback(error), status_code=400 if error else 200)


@router.get("/")
def inicio(request: Request):
    """Redirigeix segons la cookie; si no n'hi ha, mostra el login (5.5)."""
    usuario = usuario_desde_cookies(request)
    if usuario is not None:
        return RedirectResponse(_destino(usuario["role"]), status_code=303)
    return _render_login(request, None)


@router.post("/login")
def login(
    request: Request,
    nombre: str = Form(...),
    class_code: str = Form(...),
    rol: str = Form(...),
):
    """Crea l'usuari si cal, desa les 4 cookies i redirigeix al seu rol."""
    try:
        usuario = obtener_o_crear_usuario(nombre, rol, class_code)
    except ValueError as exc:
        return _render_login(request, str(exc))

    response = RedirectResponse(_destino(usuario["role"]), status_code=303)
    response.set_cookie("user_id", str(usuario["id"]))
    response.set_cookie("nombre", usuario["nombre"])
    response.set_cookie("role", usuario["role"])
    response.set_cookie("class_code", usuario["class_code"])
    return response