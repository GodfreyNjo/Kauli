"""Staff: did the customer get our emails, and did they open them?

The answers come from Brevo, the email provider, which already records every send, delivery, open, click and bounce
for the emails it sends (nothing new is added to the emails themselves). Staff see them per customer, on demand:

  - delivered, but not opened yet
  - opened (how many times, and when last), clicked
  - bounced, or blocked

An open is counted when the small image in the email is loaded. Gmail and Apple Mail load it through their own proxy,
so an open means "probably read", and an email read with images switched off shows as not opened."""
from __future__ import annotations

import os
import time
from datetime import datetime

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, mailer

router = APIRouter()
A = None
DAYS = 30
CACHE_SECONDS = 120
_cache: dict[tuple[str, int], tuple[float, list | None]] = {}
OPENED = ("opened", "loadedByProxy")
BOUNCED = ("hardBounces", "softBounces")
REFUSED = ("blocked", "invalid", "spam", "error")


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _ts(value: str) -> float:
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _get_events(email: str, days: int) -> list | None:
    """Brevo's event log for one address, oldest first. None when it cannot be read (not set up, or no answer)."""
    if not os.environ.get("BREVO_API_KEY"):
        return None
    try:
        resp = httpx.get(mailer.BREVO_EVENTS_URL, params={"email": email, "days": days, "limit": 500, "sort": "asc"},
                         headers={"api-key": os.environ["BREVO_API_KEY"], "Accept": "application/json"}, timeout=15.0)
        return resp.json().get("events", []) if resp.status_code < 300 else None
    except (httpx.HTTPError, ValueError):
        return None


def events(email: str, days: int = DAYS, refresh: bool = False) -> list | None:
    key = (email.lower(), days)
    hit = _cache.get(key)
    if hit and not refresh and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    got = _get_events(email, days)
    _cache[key] = (time.time(), got)
    return got


def _status(row: dict) -> tuple[str, str]:
    """(words, tone) for one email."""
    if row["bounced"]:
        return "Bounced: the address did not accept it", "bad"
    if row["refused"]:
        return "Not delivered (" + row["refused"] + ")", "bad"
    if row["clicks"]:
        return "Opened and clicked", "good"
    if row["opens"]:
        return "Opened", "good"
    if row["delivered"]:
        return "Delivered, not opened yet", "wait"
    return "Sent, delivery not confirmed yet", "wait"


def summarise(raw: list) -> list[dict]:
    """One row per email (grouped by Brevo's message id), newest first."""
    by_id: dict[str, dict] = {}
    for e in raw:
        mid = e.get("messageId") or ""
        fresh = {"subject": e.get("subject") or "(no subject)", "sent": 0.0, "delivered": False, "opens": 0,
                 "first_open": 0.0, "last_open": 0.0, "clicks": 0, "bounced": False, "refused": ""}
        row = by_id.setdefault(mid, fresh)
        when, kind = _ts(e.get("date")), e.get("event")
        if kind == "requests":
            row["sent"] = when
        elif kind == "delivered":
            row["delivered"] = True
        elif kind in OPENED:
            row["opens"] += 1
            row["first_open"] = row["first_open"] or when
            row["last_open"] = max(row["last_open"], when)
        elif kind == "clicks":
            row["clicks"] += 1
        elif kind in BOUNCED:
            row["bounced"] = True
        elif kind in REFUSED:
            row["refused"] = kind
        row["sent"] = row["sent"] or when
    out = []
    for row in by_id.values():
        row["status"], row["tone"] = _status(row)
        out.append(row)
    return sorted(out, key=lambda r: r["sent"], reverse=True)


def activity(email: str, refresh: bool = False) -> dict | None:
    raw = events(email, DAYS, refresh)
    return None if raw is None else {"emails": summarise(raw), "days": DAYS}


@router.get("/staff/customers/{client_id}/emails", response_class=HTMLResponse)
def staff_email_activity(request: Request, client_id: str, refresh: str = ""):
    """The email-activity card for one customer, loaded into the page on demand."""
    user = A.current_user(request)
    if not user or user["role"] != "staff":
        return RedirectResponse("/login")
    client = db.get_user(client_id)
    if not client or client["role"] != "client":
        return HTMLResponse("<p class=\"muted\">Customer not found.</p>", status_code=404)
    return A.templates.TemplateResponse(request, "_email_activity.html", {
        "data": activity(client["email"], refresh=bool(refresh)), "last_seen": client["last_seen_at"],
        "email": client["email"], "client_id": client_id})
