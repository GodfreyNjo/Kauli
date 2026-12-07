"""Quotes: staff build one from an inquiry or a company, send the client a private link, and see the answer.

The client sees the work, the price and the terms. Staff also see what the work is estimated to cost and the margin.
Amounts are always worked out here from the lines, never taken from the form.
"""
from __future__ import annotations

import html
import re
import time

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, dubbing_services, mailer, notifications, projects, rate_limit, sales_db

router = APIRouter()
A = None
MAX_LINES = 12


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


def _login() -> RedirectResponse:
    return RedirectResponse("/login", status_code=303)


def _number(value, default: float = 0.0, most: float = 1_000_000) -> float:
    try:
        return min(most, max(0.0, float(value)))
    except (TypeError, ValueError):
        return default


def _lines(data) -> list[dict]:
    """The quote's lines from the form's parallel fields; a line with no minutes is left out."""
    columns = [data.getlist(name) for name in ("item", "description", "minutes", "episodes", "rate")]
    lines = []
    for item, description, minutes, episodes, rate in zip(*columns, strict=False):
        if item not in dubbing_services.QUOTE_ITEMS or _number(minutes) <= 0:
            continue
        lines.append({"item": item, "description": str(description).strip()[:200], "minutes": _number(minutes),
                      "episodes": int(_number(episodes, 1, 10_000)) or 1,
                      "rate": round(_number(rate, dubbing_services.rate(item), 10_000), 2)})
    return lines[:MAX_LINES]


def _values(data) -> dict:
    def text(name: str, limit: int) -> str:
        return str(data.get(name) or "").strip()[:limit]
    return {"client_name": text("client_name", 120), "client_email": text("client_email", 200).lower(),
            "company": text("company", 160), "title": text("title", 160), "lines": _lines(data),
            "setup_fee": round(_number(data.get("setup_fee")), 2), "rush": 1 if data.get("rush") else 0,
            "notes": text("notes", 3000), "terms": text("terms", 3000),
            "valid_days": int(_number(data.get("valid_days"), 30, 365)) or 30,
            "lead_id": text("lead_id", 40) or None, "company_id": text("company_id", 40) or None}


def _blank(lead_id: str, company_id: str) -> dict:
    """A new quote, filled in from the inquiry or the company it is for."""
    quote = {"client_name": "", "client_email": "", "company": "", "title": "Dubbing", "lines": [], "setup_fee": 0,
             "rush": 0, "notes": "", "terms": dubbing_services.DEFAULT_TERMS, "valid_days": 30,
             "lead_id": lead_id, "company_id": company_id}
    company = sales_db.get_company(company_id) if company_id else None
    lead = db.get_lead(lead_id) if lead_id else None
    if company:
        quote.update(client_name=company["contact_name"], client_email=company["contact_email"],
                     company=company["name"])
    elif lead:
        quote.update(client_name=lead["name"], client_email=lead["email"], company=lead["company"] or "")
        asked = sales_db.inquiry_for(lead_id)
        if asked:
            item = asked["level"] if asked["level"] in dubbing_services.QUOTE_ITEMS else "studio"
            item = "studio_actors" if item == "studio" and asked["voices"] == "actors" else item
            minutes = _number(re.sub(r"[^\d.]", "", asked["minutes"]))
            quote["lines"] = [{"item": item, "description": f"{asked['source_lang']} to {asked['target_langs']}",
                               "minutes": minutes, "episodes": int(_number(asked["episodes"], 1)) or 1,
                               "rate": dubbing_services.rate(item)}]
            quote["setup_fee"] = dubbing_services.SETUP_FEE_USD
    return quote


def _rates_for(company_id: str | None) -> dict:
    """The rate each kind of line starts with: the company's agreed rate where there is one."""
    company = sales_db.get_company(company_id) if company_id else None
    agreed = company["rates"] if company else {}
    return {item: agreed.get(item) or dubbing_services.rate(item) for item in dubbing_services.QUOTE_ITEMS}


def _editor(request: Request, quote: dict, notice: str = "", error: str = "", status: int = 200):
    lines = [dict(line) for line in quote["lines"]]
    link = f"{A._site_base(request)}/q/{quote['token']}" if quote.get("token") else ""
    return A.templates.TemplateResponse(request, "staff_quote.html", {
        "user": A.current_user(request), "q": quote, "items": dubbing_services.QUOTE_ITEMS,
        "rates": _rates_for(quote.get("company_id")), "setup_default": dubbing_services.SETUP_FEE_USD,
        "sums": dubbing_services.totals(lines, quote["setup_fee"], bool(quote["rush"])), "lines": lines,
        "link": link, "notice": notice, "error": error}, status_code=status)


@router.get("/staff/quotes", response_class=HTMLResponse)
def quote_list(request: Request):
    user = _staff(request)
    if not user:
        return _login()
    rows = sales_db.list_quotes()
    for q in rows:
        q["sums"] = dubbing_services.totals([dict(line) for line in q["lines"]], q["setup_fee"], bool(q["rush"]))
        q["expired"] = q["status"] == "sent" and not sales_db.is_open(q)
    return A.templates.TemplateResponse(request, "staff_quotes.html", {"user": user, "quotes": rows})


@router.get("/staff/quotes/new", response_class=HTMLResponse)
def new_quote(request: Request, lead: str = "", company: str = ""):
    if not _staff(request):
        return _login()
    return _editor(request, _blank(lead, company))


@router.post("/staff/quotes")
async def create_quote(request: Request):
    user = _staff(request)
    if not user:
        return _login()
    values = _values(await request.form())
    problem = _incomplete(values)
    if problem:
        return _editor(request, values, error=problem, status=400)
    return RedirectResponse(f"/staff/quotes/{sales_db.create_quote(values, user['id'])}", status_code=303)


def _incomplete(values: dict) -> str | None:
    if not values["client_name"] or "@" not in values["client_email"]:
        return "Add the client's name and email."
    return None if values["lines"] else "Add at least one line with its length in minutes."


@router.get("/staff/quotes/{quote_id}", response_class=HTMLResponse)
def show_quote(request: Request, quote_id: str, notice: str = ""):
    if not _staff(request):
        return _login()
    quote = sales_db.get_quote(quote_id)
    return _editor(request, quote, notice=notice) if quote else HTMLResponse("Quote not found.", status_code=404)


@router.post("/staff/quotes/{quote_id}")
async def save_quote(request: Request, quote_id: str):
    if not _staff(request):
        return _login()
    quote = sales_db.get_quote(quote_id)
    if not quote:
        return HTMLResponse("Quote not found.", status_code=404)
    if quote["status"] == "accepted":
        return _editor(request, quote, error="An accepted quote is not changed. Make a copy instead.", status=409)
    values = _values(await request.form())
    problem = _incomplete(values)
    if problem:
        return _editor(request, {**quote, **values}, error=problem, status=400)
    sales_db.update_quote(quote_id, {**values, "status": "draft", "sent_at": None})  # a changed quote is sent again
    return RedirectResponse(f"/staff/quotes/{quote_id}?notice=Saved", status_code=303)


@router.post("/staff/quotes/{quote_id}/copy")
def copy_quote(request: Request, quote_id: str):
    user = _staff(request)
    quote = sales_db.get_quote(quote_id) if user else None
    if not quote:
        return _login() if not user else HTMLResponse("Quote not found.", status_code=404)
    values = {name: quote[name] for name in _blank("", "")}
    return RedirectResponse(f"/staff/quotes/{sales_db.create_quote(values, user['id'])}", status_code=303)


def _email_quote(quote: dict, link: str) -> bool:
    if not mailer.email_configured():
        return False
    name = html.escape(quote["client_name"])
    number = html.escape(str(quote["number"]))
    body = (f"<p>Hello {name},</p><p>Your quote {number} from Kauli is ready. It is valid for "
            f'{quote["valid_days"]} days.</p>'
            "<p>You can accept it on the quote page, or reply to this email with questions.</p>")
    ok, _detail = mailer.send_as("team", quote["client_email"], f"Your Kauli quote {quote['number']}",
                                 mailer.wrap_email_html(body, title=f"Your quote {quote['number']}",
                                                        cta_text="View the quote", cta_url=link, signoff="Kauli Team"))
    return ok


@router.post("/staff/quotes/{quote_id}/send")
def send_quote(request: Request, quote_id: str):
    if not _staff(request):
        return _login()
    quote = sales_db.get_quote(quote_id)
    if not quote or quote["status"] == "accepted":
        return RedirectResponse("/staff/quotes", status_code=303)
    sales_db.update_quote(quote_id, {"status": "sent", "sent_at": time.time()})
    if quote["lead_id"]:
        db.set_lead_status(quote["lead_id"], "proposal")
    sent = _email_quote(quote, f"{A._site_base(request)}/q/{quote['token']}")
    notice = "Sent by email" if sent else "Marked as sent. Email is not set up here: copy the link and send it yourself"
    return RedirectResponse(f"/staff/quotes/{quote_id}?notice={notice}", status_code=303)


# ------------------------------------------------------------------------------------------------ the client's side
def _public(request: Request, quote: dict, status: int = 200):
    lines = [dict(line) for line in quote["lines"]]
    return A.templates.TemplateResponse(request, "quote_view.html", {
        "q": quote, "lines": lines, "items": dubbing_services.QUOTE_ITEMS, "open": sales_db.is_open(quote),
        "expires": sales_db.expires_at(quote),
        "sums": dubbing_services.totals(lines, quote["setup_fee"], bool(quote["rush"]))},
        status_code=status, headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"})


@router.get("/q/{token}", response_class=HTMLResponse)
def view_quote(request: Request, token: str):
    quote = sales_db.quote_by_token(token)
    if not quote or (quote["status"] == "draft" and not _staff(request)):
        return HTMLResponse("This quote is not available.", status_code=404)
    return _public(request, quote)


@router.post("/q/{token}")
def answer_quote(request: Request, token: str, answer: str = Form(""), full_name: str = Form("")):
    allowed, _retry = rate_limit.check(f"quote:{rate_limit.client_ip(request)}", limit=10, window_s=600)
    quote = sales_db.quote_by_token(token)
    if not allowed or not quote:
        return HTMLResponse("This quote is not available.", status_code=429 if not allowed else 404)
    name = full_name.strip()[:120]
    if not sales_db.is_open(quote) or answer not in ("accepted", "declined") or not name:
        return _public(request, quote, 400)
    sales_db.update_quote(quote["id"], {"status": answer, "decided_at": time.time(), "decided_name": name})
    project = projects.start(request, quote) if answer == "accepted" else None
    if answer == "accepted" and quote["lead_id"]:
        db.set_lead_status(quote["lead_id"], "won")
    link = f"{A._site_base(request)}/staff/quotes/{quote['id']}"
    notifications.notify_staff(f"Quote {quote['number']} {answer}",
                               f"{html.escape(name)} {answer} quote {quote['number']}.\n{link}")
    db.notify_all_staff("lead", f"Quote {quote['number']} {answer} by {name}", link=f"/staff/quotes/{quote['id']}")
    return RedirectResponse(f"/p/{project['token']}" if project else f"/q/{token}", status_code=303)
