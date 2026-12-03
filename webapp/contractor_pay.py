"""Paying independent contractors: per finished minute, once a month, with a statement.

Approved work waits for the monthly pay run. The run lists what each person is owed, can take off withholding tax, and
gives a file to pay from. Nothing here moves money: staff send it (M-Pesa, PayPal, Wise or bank) and record it.
"""
from __future__ import annotations

import csv
import io
import time

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from . import contractors_db, db

router = APIRouter()
A = None
# the usual US dollars per finished minute for each service: a new assignment starts here
RATE_CARD = {"translator": 3.0, "dubbing_editor": 2.5, "audio_engineer": 2.0, "reviewer": 0.8, "project_manager": 0.9,
             "voice_actor": 2.5}
METHODS = {"mpesa": "M-Pesa (phone number)", "paypal": "PayPal (email)", "wise": "Wise (email)",
           "bank": "Bank transfer (we ask for the details separately)"}
# Kenya's published withholding rates on professional fees; an accountant confirms whether and when they apply
TAX_RESIDENCY = {"ke": ("Resident in Kenya", 5.0), "other": ("Resident elsewhere", 20.0)}
PAY_DAY = "by the 5th of the following month"


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _admin(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" and user["is_admin"] else None


def amount(work: dict) -> float:
    return round((work["rate_per_min"] + work["bonus_per_min"]) * work["minutes"], 2)


def run_lines(work: list[dict], withhold: bool) -> list[dict]:
    """One line per contractor: what they are owed, the tax taken off, and where to send the rest."""
    people: dict[str, dict] = {}
    for item in work:
        line = people.get(item["actor_id"])
        if line is None:
            actor = db.get_voice_actor(item["actor_id"]) or {"name": "Removed", "email": ""}
            payout = contractors_db.payout_details(item["actor_id"])
            line = people[item["actor_id"]] = {"actor_id": item["actor_id"], "name": actor["name"],
                                               "email": actor.get("email") or "", "payout": payout, "jobs": [],
                                               "gross": 0.0}
        line["jobs"].append(item)
        line["gross"] = round(line["gross"] + amount(item), 2)
    for line in people.values():
        residency = line["payout"].get("residency")
        rate = TAX_RESIDENCY[residency][1] if withhold and residency in TAX_RESIDENCY else 0.0
        line["tax_rate"], line["tax"] = rate, round(line["gross"] * rate / 100, 2)
        line["net"] = round(line["gross"] - line["tax"], 2)
    return sorted(people.values(), key=lambda x: x["name"].lower())


def payment_file(lines: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["name", "email", "method", "pay to", "jobs", "gross USD", "withholding tax USD", "net USD"])
    for line in lines:
        row = [line["name"], line["email"], METHODS.get(line["payout"].get("method"), "Not given"),
               line["payout"].get("handle", ""), str(len(line["jobs"])), f"{line['gross']:.2f}", f"{line['tax']:.2f}",
               f"{line['net']:.2f}"]
        writer.writerow([f"'{c}" if c.startswith(("=", "+", "-", "@")) else c for c in row])   # never a formula
    return out.getvalue()


@router.get("/staff/payouts", response_class=HTMLResponse)
def pay_run(request: Request, tax: str = "", notice: str = ""):
    user = _admin(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return A.templates.TemplateResponse(request, "staff_payouts.html", {
        "user": user, "lines": run_lines(contractors_db.payable(), tax == "1"), "withhold": tax == "1",
        "methods": METHODS, "pay_day": PAY_DAY, "runs": contractors_db.pay_runs(), "notice": notice})


@router.get("/staff/payouts/file.csv")
def pay_file(request: Request, tax: str = ""):
    if not _admin(request):
        return RedirectResponse("/login", status_code=303)
    name = f"kauli_pay_run_{time.strftime('%Y-%m-%d')}.csv"
    return Response(payment_file(run_lines(contractors_db.payable(), tax == "1")), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/staff/payouts/pay")
def record_payment(request: Request, actor_id: str = Form(""), reference: str = Form(""), tax: str = Form("")):
    """Staff have sent one contractor's money: mark that person's approved work paid in this run."""
    if not _admin(request):
        return RedirectResponse("/login", status_code=303)
    lines = run_lines([w for w in contractors_db.payable() if w["actor_id"] == actor_id], tax == "1")
    if not lines or not reference.strip():
        return RedirectResponse("/staff/payouts?notice=Add+the+payment+reference", status_code=303)
    run = time.strftime("%Y-%m-%d")
    contractors_db.mark_paid([w["id"] for w in lines[0]["jobs"]], run, reference.strip()[:120], lines[0]["tax_rate"])
    return RedirectResponse(f"/staff/payouts?tax={tax}&notice=Recorded", status_code=303)


@router.get("/staff/payouts/statement/{run}/{actor_id}", response_class=HTMLResponse)
def statement(request: Request, run: str, actor_id: str):
    """A remittance statement: what was paid, for which work, and what was withheld."""
    user = A.current_user(request)
    mine = db.get_voice_actor_by_user_id(user["id"]) if user and user["role"] == "voice_actor" else None
    if not _admin(request) and not (mine and mine["id"] == actor_id):
        return RedirectResponse("/login", status_code=303)
    work = contractors_db.paid_in(run, actor_id)
    actor = db.get_voice_actor(actor_id)
    if not work or not actor:
        return HTMLResponse("No payment found.", status_code=404)
    gross = round(sum(amount(w) for w in work), 2)
    tax = round(sum(amount(w) * w["tax_rate"] / 100 for w in work), 2)
    rows = [["Job", "Service", "Minutes", "Rate", "Extra", "Amount (US$)", "Reference"]]
    rows += [[w["original_filename"] or w["order_id"], w["role"].replace("_", " "), f"{w['minutes']:g}",
              f"{w['rate_per_min']:.2f}", f"{w['bonus_per_min']:.2f}", f"{amount(w):.2f}", w["paid_reference"]]
             for w in work]
    blocks = [("title", "Remittance statement"),
              ("facts", [("Independent contractor", actor["name"]), ("Pay run", run)]), ("table", rows),
              ("facts", [("Gross", f"US${gross:,.2f}"), ("Withholding tax", f"US${tax:,.2f}"),
                         ("Paid", f"US${gross - tax:,.2f}")])]
    return A.templates.TemplateResponse(request, "sales_document.html", {
        "name": "Remittance statement", "number": run, "blocks": blocks, "word_url": ""})


@router.post("/actor/payout")
def save_payout(request: Request, method: str = Form(""), handle: str = Form(""), residency: str = Form(""),
                tax_id: str = Form("")):
    user = A.current_user(request)
    actor = db.get_voice_actor_by_user_id(user["id"]) if user and user["role"] == "voice_actor" else None
    if not actor:
        return RedirectResponse("/login", status_code=303)
    if method not in METHODS or residency not in TAX_RESIDENCY or (method != "bank" and not handle.strip()):
        return RedirectResponse("/actor?error=Choose+how+to+be+paid,+where+to+send+it+and+where+you+are+resident.",
                                status_code=303)
    contractors_db.set_payout_details(actor["id"], {"method": method, "handle": handle.strip()[:120],
                                                    "residency": residency, "tax_id": tax_id.strip()[:40]})
    return RedirectResponse("/actor?notice=Payment+details+saved.", status_code=303)
