"""Registration, login, logout and the session dependency (AUTH-01..04).

Passwords are stored only as pwdlib Argon2id hashes. The session cookie (signed by
Starlette's SessionMiddleware, configured in main.py) carries only `user_id`.
Nothing here logs or renders a submitted password.
"""
import re
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import records
from .models import User

templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")

password_hash = PasswordHash.recommended()
# Verified against when the user does not exist, so unknown users cost the same time.
_DUMMY_HASH = password_hash.hash("contraseña-ficticia-para-igualar-tiempos")

USERNAME_RE = re.compile(r"[A-Za-z0-9._-]{3,32}")
MIN_PASSWORD = 8

MSG_USERNAME = "El usuario debe tener entre 3 y 32 caracteres (letras, números, punto, guion o guion bajo)"
MSG_PASSWORD = "La contraseña debe tener al menos 8 caracteres"
MSG_MISMATCH = "Las contraseñas no coinciden"
MSG_EXISTS = "Ese nombre de usuario ya existe"
MSG_LOGIN = "Usuario o contraseña incorrectos"
MSG_EMPTY = "Escribe el usuario y la contraseña"


class UserExists(Exception):
    pass


class LoginRequired(Exception):
    pass


def hash_password(plain):
    return password_hash.hash(plain)


def verify_password(plain, hashed):
    return password_hash.verify(plain, hashed)


def get_db(request: Request):
    with request.app.state.sessions() as session:
        yield session


def validate_new_user(username, password):
    if USERNAME_RE.fullmatch(username or "") is None:
        raise ValueError(MSG_USERNAME)
    if len(password or "") < MIN_PASSWORD:
        raise ValueError(MSG_PASSWORD)


def create_user(session, username, password):
    """Insert a user. A duplicate username (even from a concurrent request) is UserExists."""
    validate_new_user(username, password)
    user = User(username=username, password_hash=hash_password(password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise UserExists(username) from None
    return user


def current_user(request: Request, session=Depends(get_db)):
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    return session.get(User, user_id)


def require_user(user=Depends(current_user)):
    if user is None:
        raise LoginRequired()
    return user


def _login(request, user):
    request.session.clear()
    request.session["user_id"] = user.id


router = APIRouter()


def _log_event(session, type, user_id):
    """A login or logout event: only the user id, never a name, password or form field."""
    records.add_event(session, type, user_id=user_id, source="app")
    session.commit()


def _form(request, name, error=None, username="", status_code=200):
    return templates.TemplateResponse(
        request, name, {"user": None, "error": error, "username": username}, status_code=status_code
    )


@router.get("/login")
def login_page(request: Request):
    return _form(request, "login.html")


@router.post("/login")
def login(request: Request, username: str = Form(""), password: str = Form(""), session=Depends(get_db)):
    if not username.strip() or not password:
        return _form(request, "login.html", MSG_EMPTY, username, 400)
    user = session.scalar(select(User).where(User.username == username))
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not ok:
        return _form(request, "login.html", MSG_LOGIN, username, 400)
    _login(request, user)
    _log_event(session, "login", user.id)
    return RedirectResponse("/", status_code=303)


@router.get("/register")
def register_page(request: Request):
    return _form(request, "register.html")


@router.post("/register")
def register(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    password2: str = Form(""),
    session=Depends(get_db),
):
    try:
        validate_new_user(username, password)
        if password != password2:
            raise ValueError(MSG_MISMATCH)
        user = create_user(session, username, password)
    except ValueError as e:
        return _form(request, "register.html", str(e), username, 400)
    except UserExists:
        return _form(request, "register.html", MSG_EXISTS, username, 400)
    _login(request, user)
    _log_event(session, "login", user.id)
    return RedirectResponse("/", status_code=303)


@router.post("/logout")
def logout(request: Request, session=Depends(get_db)):
    user_id = request.session.get("user_id")
    request.session.clear()
    if user_id is not None and session.get(User, user_id) is not None:
        _log_event(session, "logout", user_id)
    return RedirectResponse("/login", status_code=303)
