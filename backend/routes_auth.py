# Propietari: P2 — Rutes d'autenticació i cookies (Secció 5.5, 5.7, 5.8 i 5.9).
"""GET /, POST /login, registre, unir-se a una classe i /logout.

v2.1 (Secció 5.9): s'entra amb un compte (usuari + contrasenya); el rol és el del
compte i es tria només en registrar-se. L'entrada antiga (nom + rol, sense
contrasenya) només funciona en mode demo (CUINA_LOGIN_DEMO=1: tests i assajos).
Les cookies no estan signades (seguretat de demo).
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from backend import bus, cuentas, db
from backend.db import obtener_o_crear_usuario, obtener_usuario_por_id

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"

router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

COOKIES = ("user_id", "nombre", "role", "class_code", "cuenta_id")


def modo_demo() -> bool:
    return os.environ.get("CUINA_LOGIN_DEMO") == "1"


def usuario_desde_cookies(request: Request) -> dict | None:
    """Retorna l'usuari de la cookie user_id, o None si no hi ha sessió."""
    user_id = request.cookies.get("user_id")
    if not user_id:
        return None
    return obtener_usuario_por_id(user_id)


def cuenta_desde_cookies(request: Request) -> dict | None:
    """Compte de la sessió (None en sessions de demo sense compte)."""
    cuenta = cuentas.obtener_cuenta(request.cookies.get("cuenta_id"))
    if cuenta is not None:
        return cuenta
    return cuentas.cuenta_de_usuario(request.cookies.get("user_id"))


def _destino(role: str) -> str:
    return "/profesor" if role == "profesor" else "/alumno"


def _render(request: Request, name: str, context: dict, status: int = 200) -> Response:
    return templates.TemplateResponse(request=request, name=name, context=context, status_code=status)


def _render_login(request: Request, error: str | None, datos: dict | None = None) -> Response:
    return _render(request, "login.html", {"error": error, "datos": datos or {}, "modo_demo": modo_demo()},
                   200 if error is None else 400)


def _sessio(usuario: dict, cuenta: dict | None, destino: str | None = None) -> Response:
    response = RedirectResponse(destino or _destino(usuario["role"]), status_code=303)
    response.set_cookie("user_id", str(usuario["id"]))
    response.set_cookie("nombre", usuario["nombre"])
    response.set_cookie("role", usuario["role"])
    response.set_cookie("class_code", usuario["class_code"])
    if cuenta is not None:
        response.set_cookie("cuenta_id", str(cuenta["id"]))
    return response


@router.get("/")
def inicio(request: Request):
    """Redirigeix segons la cookie; si no n'hi ha, mostra el login (5.5)."""
    usuario = usuario_desde_cookies(request)
    if usuario is not None:
        return RedirectResponse(_destino(usuario["role"]), status_code=303)
    if cuenta_desde_cookies(request) is not None:  # alumne amb compte però sense classe
        return RedirectResponse("/unir", status_code=303)
    return _render_login(request, None)


# --- Classes: regles comunes (Secció 5.8) -----------------------------------------

def _clase_para_alumno(clase_net: str) -> dict:
    if not clase_net:
        raise ValueError("Escriu el codi de classe que et dona el professor.")
    clase = db.obtener_clase(clase_net)
    if clase is None:
        raise ValueError(f"No hi ha cap classe amb el codi {clase_net}. Revisa'l amb el teu professor.")
    if clase["estado"] == "cerrada":
        raise ValueError("Aquesta classe ja s'ha acabat. Demana al professor el codi de la nova.")
    return clase


def _anunciar(usuario: dict) -> None:
    bus.publicar(usuario["class_code"], "alumno_unido", {"alumno_id": usuario["id"], "nombre": usuario["nombre"]})


def _abrir_clase_profesor(usuario: dict, clase_net: str) -> dict:
    """Obre (o reserva) la classe del codi per a aquest professor."""
    if not clase_net:
        return usuario
    clase = db.obtener_clase(clase_net)
    if clase is None:
        db.crear_clase(usuario["id"], clase_net, clase_net)
    elif clase["profesor_id"] not in (None, usuario["id"]):
        raise ValueError("Aquest codi és d'una classe d'un altre professor.")
    else:
        db.asegurar_clase(clase_net, profesor_id=usuario["id"])
    db.abrir_clase_profesor(usuario["id"], clase_net)
    return {**usuario, "class_code": clase_net}


def _entrar_amb_compte(cuenta: dict, clase_net: str, avatar: str = "") -> Response:
    if cuenta["rol"] == "profesor":
        usuario = _abrir_clase_profesor(cuentas.usuario_profesor(cuenta), clase_net)
        return _sessio(usuario, cuenta)
    if not clase_net:
        # Sense codi: torna a l'última classe on era, si encara no s'ha acabat.
        for anterior in cuentas.clases_de_cuenta(cuenta["id"]):
            clase = db.obtener_clase(anterior)
            if clase is not None and clase["estado"] != "cerrada":
                clase_net = anterior
                break
    if not clase_net:
        response = RedirectResponse("/unir", status_code=303)
        response.set_cookie("cuenta_id", str(cuenta["id"]))
        return response
    _clase_para_alumno(clase_net)
    usuario = cuentas.usuario_en_clase(cuenta, clase_net)
    db.fijar_avatar(usuario["id"], avatar)
    _anunciar(usuario)
    return _sessio(usuario, cuenta)


# --- Login -------------------------------------------------------------------

@router.post("/login")
def login(
    request: Request,
    usuario: str = Form(""),
    password: str = Form(""),
    class_code: str = Form(""),
    nombre: str = Form(""),
    rol: str = Form(""),
    avatar: str = Form(""),
):
    """Entrada amb compte. Mode demo (CUINA_LOGIN_DEMO=1): també amb nom + rol, com a la v2."""
    clase_net = db.normalizar_class_code(class_code)
    datos = {"usuario": usuario, "class_code": class_code}
    if rol and modo_demo() and not usuario:
        return _login_demo(request, nombre, clase_net, rol, avatar)
    cuenta = cuentas.autenticar(usuario, password)
    if cuenta is None:
        return _render_login(request, "Usuari o contrasenya incorrectes.", datos)
    try:
        return _entrar_amb_compte(cuenta, clase_net, avatar)
    except ValueError as exc:
        return _render_login(request, str(exc), datos)


def _login_demo(request: Request, nombre: str, clase_net: str, rol: str, avatar: str = "") -> Response:
    rol_net = str(rol or "").strip().lower()
    try:
        if rol_net == "alumno":
            _clase_para_alumno(clase_net)
            if not str(nombre or "").strip():
                raise ValueError("El nom és obligatori.")
            usuario = obtener_o_crear_usuario(nombre, "alumno", clase_net)
            db.fijar_avatar(usuario["id"], avatar)
            _anunciar(usuario)
        elif rol_net == "profesor":
            usuario = _abrir_clase_profesor(db.obtener_o_crear_profesor(nombre), clase_net)
        else:
            raise ValueError("El rol ha de ser 'alumno' o 'profesor'.")
    except ValueError as exc:
        return _render_login(request, str(exc))
    return _sessio(usuario, cuentas.cuenta_de_usuario(usuario["id"]))


# --- Registre ----------------------------------------------------------------

@router.get("/registre")
def registre_form(request: Request):
    return _render(request, "registre.html", {"error": None, "datos": {}})


@router.post("/registre")
def registre(
    request: Request,
    nombre: str = Form(""),
    usuario: str = Form(""),
    password: str = Form(""),
    password2: str = Form(""),
    rol: str = Form(""),
    class_code: str = Form(""),
    avatar: str = Form(""),
):
    datos = {"nombre": nombre, "usuario": usuario, "rol": rol, "class_code": class_code}
    if password != password2:
        return _render(request, "registre.html", {"error": "Les dues contrasenyes no coincideixen.", "datos": datos}, 400)
    clase_net = db.normalizar_class_code(class_code)
    try:
        if rol == "alumno" and clase_net:
            _clase_para_alumno(clase_net)  # abans de crear el compte, per no deixar-lo a mitges
        cuenta = cuentas.crear_cuenta(usuario, nombre, rol, password)
        return _entrar_amb_compte(cuenta, clase_net, avatar)
    except ValueError as exc:
        return _render(request, "registre.html", {"error": str(exc), "datos": datos}, 400)


# --- Unir-se a una classe (alumne amb compte) -----------------------------------

@router.get("/unir")
def unir_form(request: Request):
    cuenta = cuenta_desde_cookies(request)
    if cuenta is None or cuenta["rol"] != "alumno":
        return RedirectResponse("/", status_code=303)
    return _render(request, "unir.html", {"cuenta": cuenta, "error": None,
                                          "usuario": usuario_desde_cookies(request)})


@router.post("/unir")
def unir(request: Request, class_code: str = Form(""), avatar: str = Form("")):
    cuenta = cuenta_desde_cookies(request)
    if cuenta is None or cuenta["rol"] != "alumno":
        return RedirectResponse("/", status_code=303)
    clase_net = db.normalizar_class_code(class_code)
    try:
        _clase_para_alumno(clase_net)
    except ValueError as exc:
        return _render(request, "unir.html", {"cuenta": cuenta, "error": str(exc),
                                              "usuario": usuario_desde_cookies(request)}, 400)
    return _entrar_amb_compte(cuenta, clase_net, avatar)


@router.get("/logout")
def logout():
    """Esborra les cookies de sessió i torna a la pantalla d'entrada."""
    response = RedirectResponse("/", status_code=303)
    for cookie in COOKIES:
        response.delete_cookie(cookie)
    return response
