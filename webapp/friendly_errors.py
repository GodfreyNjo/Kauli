"""Bare error messages ("Order not found.") shown to a person as a page with the site around it and a way back.

Many routes answer a missing or forbidden item with a one-line HTMLResponse. A browser opening one of those links got a
white page with a single sentence. This keeps every route as it is and, for a browser's GET only, wraps such a short
plain message in a page that says the same thing and offers the next step for who is looking: a customer goes back
to their orders, staff to their overview, a visitor to the home page. Programs and JSON callers are left alone.
"""
from __future__ import annotations

import html

from fastapi import Request
from fastapi.responses import HTMLResponse, Response

A = None
WRAPPED = (400, 403, 404, 410)
LONGEST = 300


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.middleware("http")(_wrap_bare_messages)


def _is_browser_page(request: Request) -> bool:
    return request.method == "GET" and "text/html" in (request.headers.get("accept") or "")


async def _wrap_bare_messages(request: Request, call_next):
    response = await call_next(request)
    kind = (response.headers.get("content-type") or "").split(";")[0]
    if response.status_code not in WRAPPED or kind != "text/html" or not _is_browser_page(request):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    text = body.decode("utf-8", "replace").strip()
    if len(text) > LONGEST or "<" in text:
        return Response(body, status_code=response.status_code, headers=dict(response.headers))
    return _page(request, html.unescape(text) or "That page is not available.", response.status_code)


def _who(request: Request) -> str:
    try:
        user = A.current_user(request)
    except Exception:  # noqa: BLE001 - a page about an error must never fail itself
        return "visitor"
    if not user:
        return "visitor"
    return "staff" if user["role"] == "staff" else "client" if user["role"] == "client" else "visitor"


def _page(request: Request, message: str, status: int) -> HTMLResponse:
    who = _who(request)
    links = {"client": [("/account", "Go to your orders"), ("/account/home", "Home")],
             "staff": [("/staff", "Back to the overview"), ("/staff/orders", "Orders")],
             "visitor": [("/", "Go to the home page"), ("/login", "Sign in")]}[who]
    hint = {"client": "It may have been removed, or the link belongs to another account.",
            "staff": "It may have been removed or the link is incomplete.",
            "visitor": "The link may be old or incomplete. If it is yours, sign in and try again."}[who]
    context = {"user": None, "message": message, "hint": hint, "links": links, "code": status}
    return A.templates.TemplateResponse(request, "friendly_error.html", context, status_code=status,
                                        headers={"X-Robots-Tag": "noindex"})
