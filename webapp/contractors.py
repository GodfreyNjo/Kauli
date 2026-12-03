"""Independent contractors: the freelancers Kauli gives work to.

Staff (admins, since this is about money) keep the roster, assign jobs and record approval and payment. A contractor
signs up with the invited email, signs the contractor agreement, sees only their own work, and, as a dubbing editor,
opens the dubbing editor for the jobs assigned to them and nothing else.
"""
from __future__ import annotations

import html

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from . import contractor_pay, contractors_db, db, notifications, pay_model, pay_quote, rate_limit, sales_documents
from .contractor_agreement import AGREEMENT_VERSION, agreement_blocks

router = APIRouter()
A = None
SERVICES = {"voice_actor": "Voice actor", "transcriber": "Transcriber", "translator": "Translator and script adapter",
            "dubbing_editor": "Dubbing editor", "audio_engineer": "Audio engineer", "reviewer": "Quality reviewer",
            "project_manager": "Project manager"}
EDITABLE = ("awaiting_review", "editor_returned")      # an order whose dub can still be worked on


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _admin(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" and user["is_admin"] else None


def _login() -> RedirectResponse:
    return RedirectResponse("/login", status_code=303)


def _me(request: Request):
    """(user, roster row) for a signed-in contractor, else (None, None)."""
    user = A.current_user(request)
    if not user or user["role"] != "voice_actor":
        return None, None
    return user, db.get_voice_actor_by_user_id(user["id"])


def signed(actor_id: str) -> dict | None:
    return contractors_db.agreement(actor_id, AGREEMENT_VERSION)


def may_edit(user, order) -> bool:
    """Whether this contractor may work on this order in the dubbing editor: an open dubbing-editor assignment of
    theirs, a signed agreement, an active roster entry and a job that is still being worked on."""
    if not user or not order or user["role"] != "voice_actor" or order["status"] not in EDITABLE:
        return False
    actor = db.get_voice_actor_by_user_id(user["id"])
    if not actor or actor["status"] != "active" or not signed(actor["id"]):
        return False
    return bool(contractors_db.open_assignment(actor["id"], order["id"], "dubbing_editor"))


def portal_context(actor: dict) -> dict:
    """What the contractor's own page shows beside their cast voice jobs."""
    work = contractors_db.assignments(actor["id"])
    for item in work:
        item["pay"] = contractor_pay.amount(item)
    owed = sum(a["pay"] for a in work if a["status"] == "approved")
    paid = sum(a["pay"] for a in work if a["status"] == "paid")
    return {"assignments": [a for a in work if a["status"] != "cancelled"], "service_names": SERVICES,
            "agreement": signed(actor["id"]), "agreement_version": AGREEMENT_VERSION, "owed": owed, "paid": paid,
            "editable": EDITABLE, "payout": contractors_db.payout_details(actor["id"]),
            "methods": contractor_pay.METHODS, "residencies": contractor_pay.TAX_RESIDENCY,
            "ranges": pay_model.RANGES, "flat": pay_model.FLAT, "pay_day": contractor_pay.PAY_DAY}


# ------------------------------------------------------------------------------------------------ staff
@router.get("/staff/contractors", response_class=HTMLResponse)
def roster(request: Request, error: str = ""):
    user = _admin(request)
    if not user:
        return _login()
    people = db.list_voice_actors()
    for person in people:
        person["services"] = [SERVICES[s] for s in contractors_db.services(person["id"]) if s in SERVICES]
        person["signed"] = bool(signed(person["id"]))
    return A.templates.TemplateResponse(request, "staff_contractors.html", {
        "user": user, "people": people, "services": SERVICES, "error": error})


@router.post("/staff/contractors")
async def add_contractor(request: Request):
    if not _admin(request):
        return _login()
    data = await request.form()
    name, email = str(data.get("name") or "").strip()[:120], str(data.get("email") or "").strip().lower()[:200]
    chosen = [s for s in data.getlist("services") if s in SERVICES]
    languages = [part.strip() for part in str(data.get("languages") or "").split(",") if part.strip()][:20]
    if not name or "@" not in email or not chosen or not languages:
        return RedirectResponse("/staff/contractors?error=Add+a+name,+email,+languages+and+at+least+one+service.",
                                status_code=303)
    actor_id = db.create_voice_actor(name=name, languages=languages, email=email,
                                     rate_per_min_usd=_money(data.get("rate")), notes="")
    contractors_db.set_services(actor_id, chosen)
    return RedirectResponse(f"/staff/contractors/{actor_id}", status_code=303)


def _money(value) -> float | None:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return None
    return round(amount, 2) if 0 <= amount < 10_000 else None


@router.get("/staff/contractors/{actor_id}", response_class=HTMLResponse)
def contractor(request: Request, actor_id: str, notice: str = ""):
    user = _admin(request)
    actor = db.get_voice_actor(actor_id) if user else None
    if not actor:
        return _login() if not user else HTMLResponse("Contractor not found.", status_code=404)
    return A.templates.TemplateResponse(request, "staff_contractor.html", {
        "user": user, "p": actor, "services": SERVICES, "theirs": contractors_db.services(actor_id),
        "orders": contractors_db.assignable_orders(), "signup": f"{A._site_base(request)}/signup",
        "difficulties": pay_model.DIFFICULTY, "levels": pay_model.LEVELS, "contents": pay_model.CONTENT,
        "clients": pay_model.CLIENTS,
        "notice": notice, **portal_context(actor)})


@router.post("/staff/contractors/{actor_id}/services")
async def save_services(request: Request, actor_id: str):
    if not _admin(request) or not db.get_voice_actor(actor_id):
        return _login()
    data = await request.form()
    contractors_db.set_services(actor_id, [s for s in data.getlist("services") if s in SERVICES])
    return RedirectResponse(f"/staff/contractors/{actor_id}?notice=Services+saved", status_code=303)


@router.get("/staff/pay-rate")
def pay_rate(request: Request, order_id: str = "", role: str = "", difficulty: str = "", level: str = "",
             content: str = "", client: str = ""):
    """The pay model's suggestion, shown on the assign form before anything is saved."""
    if not _admin(request):
        return JSONResponse({"error": "sign in"}, status_code=401)
    order = db.get_order(order_id)
    if not order or role not in SERVICES:
        return JSONResponse({"error": "Choose a job and a role."}, status_code=400)
    return pay_quote.for_job(A, order, role, {"difficulty": difficulty, "level": level, "content": content,
                                              "client": client})


@router.post("/staff/contractors/{actor_id}/assign")
async def assign(request: Request, actor_id: str):
    user = _admin(request)
    actor = db.get_voice_actor(actor_id) if user else None
    if not actor:
        return _login()
    data = await request.form()
    text = {name: str(data.get(name) or "").strip()
            for name in ("order_id", "role", "rate", "bonus", "minutes", "due", "instructions", "difficulty", "level",
                         "content", "client")}
    order, role = db.get_order(text["order_id"]), text["role"]
    if not order or role not in SERVICES:
        return RedirectResponse(f"/staff/contractors/{actor_id}?notice=Choose+a+job+and+a+role", status_code=303)
    suggested = pay_quote.for_job(A, order, role, text)
    minutes = _money(text["minutes"]) if text["minutes"] else round(order["duration_minutes"] or 0, 2)
    typed = _money(text["rate"]) if text["rate"] else None
    contractors_db.assign(actor_id, order["id"], role, {
        "rate_per_min": suggested["rate"] if typed is None else typed, "bonus_per_min": _money(text["bonus"]) or 0,
        "rate_basis": suggested["why"] if typed is None else "Typed by staff.",
        "minutes": minutes or 0, "due": text["due"][:60], "instructions": text["instructions"][:2000]}, user["id"])
    return RedirectResponse(f"/staff/contractors/{actor_id}?notice=Work+assigned", status_code=303)


@router.post("/staff/contractors/{actor_id}/assignments/{assignment_id}")
def move(request: Request, actor_id: str, assignment_id: str, status: str = Form("")):
    if not _admin(request):
        return _login()
    work = contractors_db.assignment(assignment_id)
    allowed = {"assigned": ("cancelled",), "submitted": ("approved", "assigned", "cancelled")}   # paid: the pay run
    if work and work["actor_id"] == actor_id and status in allowed.get(work["status"], ()):
        contractors_db.set_status(assignment_id, status)
    return RedirectResponse(f"/staff/contractors/{actor_id}", status_code=303)


# ------------------------------------------------------------------------------------------------ the agreement
def _agreement_for(request: Request, actor_id: str):
    """(roster row, blocks) for staff or for that contractor themselves; (None, None) otherwise."""
    user, mine = _me(request)
    if not _admin(request) and not (user and mine and mine["id"] == actor_id):
        return None, None
    actor = db.get_voice_actor(actor_id)
    return (actor, agreement_blocks(actor, signed(actor_id))) if actor else (None, None)


@router.get("/contractor-agreement/{actor_id}.docx")
def agreement_word(request: Request, actor_id: str):
    actor, blocks = _agreement_for(request, actor_id)
    if not actor:
        return _login()
    return Response(sales_documents.to_docx(blocks), media_type=sales_documents.DOCX_TYPE,
                    headers={"Content-Disposition": 'attachment; filename="independent_contractor_agreement.docx"'})


@router.get("/contractor-agreement/{actor_id}", response_class=HTMLResponse)
def agreement_page(request: Request, actor_id: str):
    actor, blocks = _agreement_for(request, actor_id)
    if not actor:
        return _login()
    return A.templates.TemplateResponse(request, "sales_document.html", {
        "name": "Independent contractor agreement", "number": "", "blocks": blocks,
        "word_url": f"/contractor-agreement/{actor_id}.docx"})


# ------------------------------------------------------------------------------------------------ the contractor
@router.post("/actor/agreement")
def sign_agreement(request: Request, full_name: str = Form(""), agree: str = Form("")):
    user, actor = _me(request)
    if not actor:
        return _login()
    if not agree or len(full_name.strip()) < 3:
        return RedirectResponse("/actor?error=Tick+the+box+and+type+your+full+name+to+sign.", status_code=303)
    contractors_db.sign(actor["id"], AGREEMENT_VERSION, full_name.strip()[:120], rate_limit.client_ip(request))
    return RedirectResponse("/actor?notice=Agreement+signed.", status_code=303)


@router.post("/actor/assignments/{assignment_id}/submit")
def submit(request: Request, assignment_id: str):
    user, actor = _me(request)
    work = contractors_db.assignment(assignment_id) if actor else None
    if not work or work["actor_id"] != actor["id"] or work["status"] != "assigned" or not signed(actor["id"]):
        return _login() if not actor else RedirectResponse("/actor", status_code=303)
    contractors_db.set_status(assignment_id, "submitted")
    notifications.notify_staff(f"Contractor work submitted: {actor['name']}",
                               html.escape(f"{actor['name']} submitted {SERVICES.get(work['role'], work['role'])} "
                                           f"work on order {work['order_id']}.\nCheck it, then approve it."))
    db.notify_all_staff("lead", f"{actor['name']} submitted work on {work['order_id']}",
                        link=f"/staff/contractors/{actor['id']}")
    return RedirectResponse("/actor?notice=Submitted.+We+will+check+it.", status_code=303)
