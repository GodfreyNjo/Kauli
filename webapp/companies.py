"""Company accounts: who a client company is, who looks after it, what was agreed, and its quotes and orders.

The company's people sign up themselves with the contact address; their orders then show here. Nothing here creates a
login for anyone.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, dubbing_services, sales_db

router = APIRouter()
A = None
STATUSES = {"prospect": "Prospect", "active": "Active", "paused": "Paused"}


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


def _blank(lead_id: str) -> dict:
    company = {"name": "", "contact_name": "", "contact_email": "", "country": "", "account_owner": "",
               "billing_terms": "Invoice. Half to start, half on delivery, due in 14 days.", "rates": {},
               "notes": "", "status": "prospect", "lead_id": lead_id or None}
    lead = db.get_lead(lead_id) if lead_id else None
    if lead:
        asked = sales_db.inquiry_for(lead_id) or {}
        company.update(name=lead["company"] or lead["name"], contact_name=lead["name"], contact_email=lead["email"],
                       country=asked.get("country", ""), notes=lead["message"] or "")
    return company


def _values(data) -> dict:
    def text(name: str, limit: int) -> str:
        return str(data.get(name) or "").strip()[:limit]
    rates = {}
    for item in dubbing_services.QUOTE_ITEMS:
        try:
            agreed = float(data.get(f"rate_{item}") or 0)
        except ValueError:
            continue
        if 0 < agreed < 10_000:
            rates[item] = round(agreed, 2)
    status = text("status", 20)
    return {"name": text("name", 160), "contact_name": text("contact_name", 120),
            "contact_email": text("contact_email", 200).lower(), "country": text("country", 80),
            "account_owner": text("account_owner", 80), "billing_terms": text("billing_terms", 1000), "rates": rates,
            "notes": text("notes", 6000), "status": status if status in STATUSES else "prospect",
            "lead_id": text("lead_id", 40) or None}


def _page(request: Request, company: dict, error: str = "", status: int = 200):
    saved = bool(company.get("id"))
    quotes = sales_db.list_quotes(company["id"]) if saved else []
    for q in quotes:
        q["sums"] = dubbing_services.totals([dict(line) for line in q["lines"]], q["setup_fee"], bool(q["rush"]))
    orders = sales_db.company_orders(company["contact_email"]) if saved else []
    return A.templates.TemplateResponse(request, "staff_company.html", {
        "user": A.current_user(request), "c": company, "statuses": STATUSES, "items": dubbing_services.QUOTE_ITEMS,
        "standard": {item: dubbing_services.rate(item) for item in dubbing_services.QUOTE_ITEMS},
        "staff": db.list_staff_users(), "quotes": quotes, "orders": orders,
        "joined": bool(saved and db.get_user_by_email(company["contact_email"])),
        "signup": f"{A._site_base(request)}/signup", "error": error,
        "saved": request.query_params.get("saved") == "1"}, status_code=status)


@router.get("/staff/companies", response_class=HTMLResponse)
def company_list(request: Request):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    rows = sales_db.list_companies()
    owners = {s["id"]: s["display_name"] or s["email"] for s in db.list_staff_users()}
    for c in rows:
        c["owner_name"] = owners.get(c["account_owner"], "")
        c["quotes"] = len(sales_db.list_quotes(c["id"]))
    return A.templates.TemplateResponse(request, "staff_companies.html",
                                        {"user": user, "companies": rows, "statuses": STATUSES})


@router.get("/staff/companies/new", response_class=HTMLResponse)
def new_company(request: Request, lead: str = ""):
    if not _staff(request):
        return RedirectResponse("/login", status_code=303)
    return _page(request, _blank(lead))


@router.get("/staff/companies/{company_id}", response_class=HTMLResponse)
def show_company(request: Request, company_id: str):
    if not _staff(request):
        return RedirectResponse("/login", status_code=303)
    company = sales_db.get_company(company_id)
    return _page(request, company) if company else HTMLResponse("Company not found.", status_code=404)


@router.post("/staff/companies")
async def create_company(request: Request):
    return await _save(request, None)


@router.post("/staff/companies/{company_id}")
async def update_company(request: Request, company_id: str):
    return await _save(request, company_id)


async def _save(request: Request, company_id: str | None):
    if not _staff(request):
        return RedirectResponse("/login", status_code=303)
    if company_id and not sales_db.get_company(company_id):
        return HTMLResponse("Company not found.", status_code=404)
    values = _values(await request.form())
    if not values["name"] or "@" not in values["contact_email"]:
        return _page(request, {**values, "id": company_id}, "Add the company's name and a contact email.", 400)
    if company_id:
        sales_db.update_company(company_id, values)
    else:
        company_id = sales_db.create_company(values)
    return RedirectResponse(f"/staff/companies/{company_id}?saved=1", status_code=303)
