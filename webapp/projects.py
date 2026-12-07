"""A client's project, end to end.

An accepted quote becomes a project with its own private page. There the client signs the agreement, pays, sends the
files, collects the delivery, accepts it or asks for changes, pays the balance and says how it went. Staff see every
project, link the orders that make it, mark what has happened, and are told when the client does something.
"""
from __future__ import annotations

import html
import secrets
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from starlette.background import BackgroundTask

from . import billing, db, delivery_pack, delivery_push, mailer, notifications, project_flow, projects_db
from . import rate_limit, sales_db, sales_documents, studio_pack

router = APIRouter()
A = None
CLIENT_DOCUMENTS = ("quotation", "service_agreement", "statement_of_work", "nda", "deposit_invoice", "delivery_note",
                    "final_invoice")
MAX_CHANGES = 20
PAY = {"deposit": ("deposit_at", "deposit_ref"), "balance": ("final_at", "final_ref")}


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


def _link(base: str, project: dict) -> str:
    return f"{base}/p/{project['token']}"


def _email(to: str, subject: str, paragraphs: list[str], link: str) -> bool:
    if not mailer.email_configured():
        return False
    body = "".join(f"<p>{part}</p>" for part in paragraphs)
    ok, _detail = mailer.send_as("orders", to, subject, mailer.wrap_email_html(
        body, title=subject, cta_text="Open your project", cta_url=link, signoff="Kauli Team"))
    return ok


def _tell_staff(request: Request, project: dict, what: str) -> None:
    quote = project_flow.quote_of(project)
    who = quote["company"] or quote["client_name"]
    link = f"{A._site_base(request)}/staff/projects/{project['id']}"
    notifications.notify_staff(f"Project {quote['number']}: {what}", html.escape(f"{who}: {what}.") + f"\n{link}")
    db.notify_all_staff("lead", f"{who}: {what}", link=f"/staff/projects/{project['id']}")


def start(request: Request, quote: dict) -> dict:
    """Make the project of an accepted quote and send the client the link to it."""
    project = projects_db.create(quote["id"])
    _email(quote["client_email"], f"Your Kauli project {quote['number']}",
           [f"Hello {html.escape(quote['client_name'])},",
            "Thank you for accepting our quote. Your project page shows each step, from the agreement to delivery."],
           _link(A._site_base(request), project))
    return project


# ------------------------------------------------------------------------------------------------ payments
def _settle(project: dict, kind: str, reference: str) -> bool:
    column, ref_column = PAY[kind]
    return projects_db.record_once(project["id"], column, {column: time.time(), ref_column: reference})


def record_charge(data: dict) -> bool:
    """A successful card charge for a project (reference PRJ-<project>-<kind>-<random>). True when it was one of
    ours, whether or not it changed anything: the amount and currency must be what is owed."""
    parts = str(data.get("reference") or "").split("-")
    if len(parts) != 4 or parts[0] != "PRJ" or parts[2] not in PAY:
        return False
    project = projects_db.get(parts[1])
    if project:
        due = project_flow.money(project_flow.quote_of(project))[parts[2]]
        if data.get("currency") == "USD" and int(data.get("amount") or 0) >= round(due * 100):
            _settle(project, parts[2], str(data.get("reference")))
    return True


@router.post("/p/{token}/pay/{kind}")
def pay(request: Request, token: str, kind: str):
    project = projects_db.by_token(token)
    if not project or kind not in PAY or project[PAY[kind][0]] or not project["agreement_at"]:
        return RedirectResponse(f"/p/{token}", status_code=303)
    if kind == "balance" and not project["delivered_at"]:
        return RedirectResponse(f"/p/{token}", status_code=303)
    quote = project_flow.quote_of(project)
    reference = f"PRJ-{project['id']}-{kind}-{secrets.token_hex(6)}"
    result = billing.paystack_initialize(quote["client_email"], project_flow.money(quote)[kind], reference,
                                         f"{_link(A._site_base(request), project)}/paid?reference={reference}",
                                         currency="USD")
    if "authorization_url" not in result:
        return RedirectResponse(f"/p/{token}?problem=pay", status_code=303)
    return RedirectResponse(result["authorization_url"], status_code=303)


@router.get("/p/{token}/paid")
def paid(request: Request, token: str, reference: str = ""):
    """The client is back from the card page: ask the payment provider what happened, never trust the address."""
    project = projects_db.by_token(token)
    if project and reference.startswith(f"PRJ-{project['id']}-"):
        data = billing.paystack_verify(reference)
        if data.get("status") == "success" and data.get("reference") == reference:
            record_charge(data)
    return RedirectResponse(f"/p/{token}", status_code=303)


# ------------------------------------------------------------------------------------------------ the client's page
def _client_project(request: Request, token: str):
    """The project for a client's action, or None when the link is unknown or used too fast."""
    allowed, _retry = rate_limit.check(f"project:{rate_limit.client_ip(request)}", limit=40, window_s=600)
    return projects_db.by_token(token) if allowed else None


def _gone() -> HTMLResponse:
    return HTMLResponse("This project page is not available.", status_code=404)


@router.get("/p/{token}", response_class=HTMLResponse)
def project_page(request: Request, token: str, problem: str = ""):
    project = projects_db.by_token(token)
    if not project:
        return _gone()
    quote = project_flow.quote_of(project)
    orders = [db.get_order(order_id) for order_id in project["order_ids"]] if project["delivered_at"] else []
    return A.templates.TemplateResponse(request, "project_view.html", {
        "p": project, "q": quote, "steps": project_flow.steps(project), "now": project_flow.current(project),
        "money": project_flow.money(quote), "orders": [o for o in orders if o],
        "card": billing.paystack_configured(), "problem": problem, "signup": f"{A._site_base(request)}/signup"},
        headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"})


@router.get("/p/{token}/documents/{kind}", response_class=HTMLResponse)
def project_document(request: Request, token: str, kind: str):
    project = projects_db.by_token(token)
    if not project or kind not in CLIENT_DOCUMENTS:
        return _gone()
    quote = project_flow.quote_of(project)
    return A.templates.TemplateResponse(request, "sales_document.html", {
        "name": sales_documents.DOCUMENTS[kind][0], "number": quote["number"],
        "blocks": sales_documents.blocks(kind, quote), "word_url": ""},
        headers={"X-Robots-Tag": "noindex, nofollow"})


@router.post("/p/{token}/agreement")
def sign(request: Request, token: str, full_name: str = Form(""), agree: str = Form("")):
    project = _client_project(request, token)
    if not project:
        return _gone()
    if agree and len(full_name.strip()) >= 3 and projects_db.record_once(project["id"], "agreement_at", {
            "agreement_at": time.time(), "agreement_name": full_name.strip()[:120],
            "agreement_ip": rate_limit.client_ip(request)}):
        _tell_staff(request, project, "signed the services agreement")
    return RedirectResponse(f"/p/{token}", status_code=303)


@router.post("/p/{token}/materials")
def materials(request: Request, token: str, note: str = Form("")):
    project = _client_project(request, token)
    if not project:
        return _gone()
    if project["agreement_at"] and not project["delivered_at"] and note.strip():
        projects_db.update(project["id"], {"materials_note": note.strip()[:2000]})
        _tell_staff(request, project, "says the files are on their way")
    return RedirectResponse(f"/p/{token}", status_code=303)


@router.post("/p/{token}/review")
def review(request: Request, token: str, answer: str = Form(""), full_name: str = Form(""), changes: str = Form("")):
    project = _client_project(request, token)
    if not project or not project["delivered_at"] or project["accepted_at"]:
        return RedirectResponse(f"/p/{token}", status_code=303)
    if answer == "accept" and full_name.strip():
        projects_db.record_once(project["id"], "accepted_at",
                                {"accepted_at": time.time(), "accepted_name": full_name.strip()[:120]})
        _tell_staff(request, project, "accepted the delivery")
    elif answer == "changes" and changes.strip() and len(project["changes"]) < MAX_CHANGES:
        asked = [*project["changes"], {"at": time.time(), "text": changes.strip()[:3000]}]
        projects_db.update(project["id"], {"changes": asked, "delivered_at": None})
        _tell_staff(request, project, "asked for changes")
    return RedirectResponse(f"/p/{token}", status_code=303)


@router.post("/p/{token}/feedback")
def feedback(request: Request, token: str, rating: str = Form(""), comment: str = Form(""),
             may_quote: str = Form("")):
    project = _client_project(request, token)
    if not project or not project["accepted_at"] or rating not in ("1", "2", "3", "4", "5"):
        return RedirectResponse(f"/p/{token}", status_code=303)
    if projects_db.record_once(project["id"], "feedback_at", {
            "feedback_at": time.time(), "rating": int(rating), "feedback": comment.strip()[:2000],
            "may_quote": 1 if may_quote else 0}):
        _tell_staff(request, project, f"rated the project {rating} out of 5")
    return RedirectResponse(f"/p/{token}", status_code=303)


def _delivered_pack(token: str, order_id: str, studio: bool):
    """The delivery or studio pack of one of the project's jobs, once it has been delivered."""
    project = projects_db.by_token(token)
    if not project or not project["delivered_at"] or order_id not in project["order_ids"]:
        return _gone()
    order = db.get_order(order_id)
    job = A._load_job(order) if order else None
    if job is None:
        return _gone()
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)    # noqa: SIM115 - removed after it is sent
    handle.close()
    if studio:
        studio_pack.build(order, job, handle.name, project["frame_rate"], project["tc_start"])
    else:
        delivery_pack.build(order, job, handle.name)
    name = f"{'studio' if studio else 'delivery'}_{order_id}.zip"
    return FileResponse(handle.name, media_type="application/zip", filename=name,
                        background=BackgroundTask(Path(handle.name).unlink, missing_ok=True))


@router.get("/p/{token}/files/{order_id}.zip")
def files(request: Request, token: str, order_id: str):
    return _delivered_pack(token, order_id, studio=False)


@router.get("/p/{token}/studio/{order_id}.zip")
def studio_files(request: Request, token: str, order_id: str):
    return _delivered_pack(token, order_id, studio=True)


@router.get("/staff/orders/{order_id}/studio-pack.zip")
def staff_studio_pack(request: Request, order_id: str, fps: str = "24", tc: str = "00:00:00:00"):
    if not _staff(request):
        return RedirectResponse("/login", status_code=303)
    order = db.get_order(order_id)
    job = A._load_job(order) if order else None
    if job is None:
        return HTMLResponse("This job is not ready yet.", status_code=404)
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)    # noqa: SIM115 - removed after it is sent
    handle.close()
    studio_pack.build(order, job, handle.name, fps, tc)
    return FileResponse(handle.name, media_type="application/zip", filename=f"kauli_{order_id}_studio.zip",
                        background=BackgroundTask(Path(handle.name).unlink, missing_ok=True))


# ------------------------------------------------------------------------------------------------ staff
@router.get("/staff/projects", response_class=HTMLResponse)
def board(request: Request):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    rows = projects_db.everything()
    labels = {key: label for key, label, _fact in project_flow.STEPS}
    for project in rows:
        project["quote"] = project_flow.quote_of(project)
        project["step"] = labels.get(project_flow.current(project), "Completed")
        project["money"] = project_flow.money(project["quote"])
    return A.templates.TemplateResponse(request, "staff_projects.html", {"user": user, "projects": rows})


@router.get("/staff/projects/{project_id}", response_class=HTMLResponse)
def staff_project(request: Request, project_id: str, notice: str = ""):
    user = _staff(request)
    project = projects_db.get(project_id) if user else None
    if not project:
        return RedirectResponse("/login" if not user else "/staff/projects", status_code=303)
    quote = project_flow.quote_of(project)
    return A.templates.TemplateResponse(request, "staff_project.html", {
        "user": user, "p": project, "q": quote, "steps": project_flow.steps(project),
        "money": project_flow.money(quote), "link": _link(A._site_base(request), project),
        "theirs": sales_db.company_orders(quote["client_email"]),
        "linked": [o for o in (db.get_order(i) for i in project["order_ids"]) if o], "notice": notice,
        "frame_rates": studio_pack.FRAME_RATES})


def _deliver(request: Request, project: dict) -> str:
    """Mark the project delivered, push the files to the client's own system where they set one up, and email them."""
    projects_db.update(project["id"], {"delivered_at": time.time()})
    quote, base = project_flow.quote_of(project), A._site_base(request)
    orders = [o for o in (db.get_order(i) for i in project["order_ids"]) if o]
    pushed = sum(delivery_push.push(A, base, project, quote, order) for order in orders)
    sent = _email(quote["client_email"], f"Your delivery is ready: {quote['number']}",
                  [f"Hello {html.escape(quote['client_name'])},",
                   "Your files are ready. Download them, then accept the delivery or tell us what to change."],
                  _link(base, project))
    told = "the client emailed" if sent else "send the client the project link"
    return f"Delivered: {told}" + (f"; {pushed} job(s) pushed to their system" if pushed else "")


def _staff_action(request: Request, project: dict, action: str, value: str) -> str:
    """Do one thing staff record on a project; returns the notice to show."""
    if action == "link" and db.get_order(value) and value not in project["order_ids"]:
        projects_db.update(project["id"], {"order_ids": [*project["order_ids"], value]})
        return "Job linked"
    if action == "unlink" and value in project["order_ids"]:
        projects_db.update(project["id"], {"order_ids": [i for i in project["order_ids"] if i != value]})
        return "Job removed"
    if action in ("deposit", "balance") and value:
        return "Payment recorded" if _settle(project, action, value[:120]) else "Already recorded"
    if action == "materials":
        projects_db.update(project["id"], {"materials_at": time.time()})
        return "Files marked as received"
    if action == "timing" and "|" in value:
        fps, start = studio_pack.check_timing(*value.split("|", 1))
        projects_db.update(project["id"], {"frame_rate": fps, "tc_start": start})
        return f"Studio pack timing: {fps} fps from {start}"
    if action == "deliver" and project["order_ids"]:
        return _deliver(request, project)
    return "Nothing changed: check the details"


@router.post("/staff/projects/{project_id}")
def staff_record(request: Request, project_id: str, action: str = Form(""), value: str = Form(""),
                 fps: str = Form(""), start: str = Form("")):
    if not _staff(request):
        return RedirectResponse("/login", status_code=303)
    project = projects_db.get(project_id)
    if not project:
        return RedirectResponse("/staff/projects", status_code=303)
    notice = _staff_action(request, project, action, value.strip() or f"{fps}|{start}")
    return RedirectResponse(f"/staff/projects/{project_id}?notice={notice}", status_code=303)
