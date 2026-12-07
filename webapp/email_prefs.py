"""Unsubscribing from Kauli's emails, the way the law and the big mailbox providers expect it.

  Every email that is not about an order or a payment (newsletters, tips, reminders, review requests) carries an
  "Unsubscribe" link in its footer AND the List-Unsubscribe headers, so Gmail, Yahoo and Apple Mail show their own
  Unsubscribe button next to the sender. Both go to /unsubscribe/<account id>:

    GET   shows one button, "Unsubscribe" (no login, no questions). Opening the link changes nothing by itself, because
          mail security scanners open every link in an email: a GET that unsubscribed would opt people out unasked;
    POST  unsubscribes. From that button it shows a page that says so, with Resubscribe; the "one-click" POST the
          mailbox provider sends by itself (RFC 8058) gets a short plain answer;
    POST /resubscribe/<id>  puts the account back, but only with the signed token that the unsubscribed page carries, so
                            nobody can opt another person back in to marketing without them asking.

  Only marketing consent changes. Order updates, receipts and security notices are never switched off by this: they are
  how the account works, and the page says so. The same switch lives in Settings, Notifications.
"""
from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse

from . import db

router = APIRouter()
A = None
CONTACT = "hello@kauli-forgemedia.com"


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


# -------------------------------------------------------------------------------------------------- the headers
def unsubscribe_url(base: str, user_id: str) -> str:
    return f"{base.rstrip('/')}/unsubscribe/{user_id}"


def opt_out_headers(to: str, base: str) -> dict | None:
    """List-Unsubscribe headers for a message to this address, or None when it is not a Kauli account."""
    user = db.get_user_by_email((to or "").strip().lower())
    if not user:
        return None
    return {"List-Unsubscribe": f"<{unsubscribe_url(base, user['id'])}>, <mailto:{CONTACT}?subject=Unsubscribe>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}


# -------------------------------------------------------------------------------------------------- the tokens
def _serializer():
    from itsdangerous import URLSafeSerializer
    return URLSafeSerializer(A._session_secret, salt="email-prefs")


def token(user_id: str) -> str:
    return _serializer().dumps(user_id)


def token_ok(user_id: str, value: str) -> bool:
    from itsdangerous import BadSignature
    try:
        return _serializer().loads(value or "") == user_id
    except BadSignature:
        return False


# -------------------------------------------------------------------------------------------------- the page
def _page(request: Request, mode: str, user_id: str = "") -> HTMLResponse:
    """One small standalone page (email_pref.html): mode is done, back, failed or missing."""
    resp = A.templates.TemplateResponse(request, "email_pref.html", {
        "mode": mode, "user_id": user_id, "contact": CONTACT, "resub_token": token(user_id) if user_id else "",
        "title": {"done": "You are unsubscribed", "back": "Subscribed again", "confirm": "Unsubscribe"}.get(
            mode, "Email preferences")})
    resp.headers["X-Robots-Tag"] = "noindex"
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ------------------------------------------------------------------------------------------------- the routes
@router.get("/unsubscribe/{user_id}", response_class=HTMLResponse)
def unsubscribe(request: Request, user_id: str):
    """No login: the link in the email is the proof. The page asks once, with one button; nothing changes yet."""
    if not db.get_user(user_id):
        return _page(request, "missing")
    return _page(request, "confirm", user_id)


@router.post("/unsubscribe/{user_id}")
def unsubscribe_one_click(request: Request, user_id: str, confirm: str = Form("")):
    """The page's Unsubscribe button and the mailbox provider's one-click Unsubscribe (RFC 8058) both post here.
    Only marketing consent changes."""
    known = bool(db.get_user(user_id))
    if known:
        db.set_marketing_consent(user_id, False, _ip(request))
    if confirm:
        return _page(request, "done" if known else "missing", user_id if known else "")
    return PlainTextResponse("Unsubscribed")


@router.post("/resubscribe/{user_id}", response_class=HTMLResponse)
def resubscribe(request: Request, user_id: str, t: str = Form("")):
    if not db.get_user(user_id) or not token_ok(user_id, t):
        return _page(request, "failed")
    db.set_marketing_consent(user_id, True, _ip(request))
    return _page(request, "back")
