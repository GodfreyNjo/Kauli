"""What to call a customer: their real first name, not the start of their email address.

Google sign-in carries the person's name, so it is stored the first time (and replaces a stored email handle on a
later sign-in). An account that still has only its email handle sees one small "Account name" box on Home until
it saves a name or closes the box.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from . import db

router = APIRouter()
A = None


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)
    app_module.templates.env.globals["needs_name"] = needs_name


def name_from_auth(session) -> str:
    """The person's name from the sign-in provider (Google gives full_name / name), or ""."""
    try:
        meta = getattr(session.user, "user_metadata", None) or {}
    except AttributeError:
        return ""
    name = str(meta.get("full_name") or meta.get("name") or "").strip()
    return name[:80] if name and "@" not in name else ""


def is_handle(display_name: str | None, email: str | None) -> bool:
    """True when the stored name is only the email address's first part (or empty)."""
    name = (display_name or "").strip()
    prefix = (email or "").split("@")[0].strip()
    return not name or name.lower() == prefix.lower()


def adopt_auth_name(user_id: str, email: str, session) -> None:
    """Keeps the provider's real name when all we have is the email handle. Never overwrites a name someone typed."""
    name = name_from_auth(session)
    row = db.get_user(user_id)
    if name and row and is_handle(row["display_name"], email):
        db.update_profile(user_id, name)


def needs_name(user) -> bool:
    try:
        is_client = bool(user) and user["role"] == "client" and not dict(user).get("is_guest")
        return is_client and is_handle(user["display_name"], user["email"])
    except (KeyError, IndexError, TypeError):
        return False


@router.post("/account/name")
def save_name(request: Request, name: str = Form("")):
    user = A.current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    clean = re.sub(r"\s+", " ", name).strip()[:80]
    if clean and "@" not in clean:
        db.update_profile(user["id"], clean)
    return RedirectResponse("/account/home", status_code=303)
