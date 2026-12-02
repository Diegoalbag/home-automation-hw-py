"""The house page and its JSON state, both behind the login."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from . import control
from .auth import get_db, require_user, templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def house(request: Request, user=Depends(require_user), session=Depends(get_db)):
    return templates.TemplateResponse(request, "dashboard.html", {"user": user, "snap": control.snapshot(session)})


@router.get("/api/state")
def state(user=Depends(require_user), session=Depends(get_db)):
    return control.snapshot(session)
