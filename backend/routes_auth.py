# Propietari: P2 — Rutes d'autenticació i cookies (Secció 5.5 i 5.7).
"""GET / i POST /login. Les cookies no estan signades (seguretat de demo)."""

from __future__ import annotations

from html import escape
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from backend import bus, db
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
    class_code: str = Form(""),
    rol: str = Form(...),
):
    """Crea l'usuari si cal, desa les 4 cookies i redirigeix al seu rol.

    v2.1 (Secció 5.8): l'alumne només entra a una classe que existeix i no està
    acabada; el professor entra amb el nom i el codi és opcional.
    """
    rol_net = str(rol or "").strip().lower()
    clase_net = db.normalizar_class_code(class_code)
    try:
        if rol_net == "alumno":
            usuario = _login_alumno(nombre, clase_net)
        elif rol_net == "profesor":
            usuario = _login_profesor(nombre, clase_net)
        else:
            raise ValueError("El rol ha de ser 'alumno' o 'profesor'.")
    except ValueError as exc:
        return _render_login(request, str(exc))

    response = RedirectResponse(_destino(usuario["role"]), status_code=303)
    response.set_cookie("user_id", str(usuario["id"]))
    response.set_cookie("nombre", usuario["nombre"])
    response.set_cookie("role", usuario["role"])
    response.set_cookie("class_code", usuario["class_code"])
    return response


def _login_alumno(nombre: str, clase_net: str) -> dict:
    if not clase_net:
        raise ValueError("Escriu el codi de classe que et dona el professor.")
    if not str(nombre or "").strip():
        raise ValueError("El nom és obligatori.")
    clase = db.obtener_clase(clase_net)
    if clase is None:
        raise ValueError(f"No hi ha cap classe amb el codi {clase_net}. Revisa'l amb el teu professor.")
    if clase["estado"] == "cerrada":
        raise ValueError("Aquesta classe ja s'ha acabat. Demana al professor el codi de la nova.")
    usuario = obtener_o_crear_usuario(nombre, "alumno", clase_net)
    bus.publicar(clase_net, "alumno_unido", {"alumno_id": usuario["id"], "nombre": usuario["nombre"]})
    return usuario


def _login_profesor(nombre: str, clase_net: str) -> dict:
    usuario = db.obtener_o_crear_profesor(nombre)
    if clase_net:
        clase = db.obtener_clase(clase_net)
        if clase is None:
            # Codi lliure: el professor crea (reserva) aquesta classe.
            db.crear_clase(usuario["id"], clase_net, clase_net)
        elif clase["profesor_id"] not in (None, usuario["id"]):
            raise ValueError("Aquest codi és d'una classe d'un altre professor.")
        else:
            db.asegurar_clase(clase_net, profesor_id=usuario["id"])
        db.abrir_clase_profesor(usuario["id"], clase_net)
        usuario = {**usuario, "class_code": clase_net}
    return usuario


@router.get("/logout")
def logout():
    """Esborra les 4 cookies de sessió i torna a la pantalla d'entrada."""
    response = RedirectResponse("/", status_code=303)
    for cookie in ("user_id", "nombre", "role", "class_code"):
        response.delete_cookie(cookie)
    return response
