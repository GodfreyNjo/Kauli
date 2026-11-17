"""Change an order's instructions after reaching the payment page, then carry on paying.

A customer who sees the price and remembers something (label the speakers, full verbatim, a note for the editor)
can step back, change it and return to pay, without starting the order again. Only while the order is waiting to
be paid: the price does not depend on these choices, so it stays the same, and once the work has started the
instructions are what the editor is already following (a change then goes by message, see db.set_job_instructions).
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db

router = APIRouter()
A = None
EDITABLE = ("pending_payment",)


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _own_order(request: Request, order_id: str):
    user = A.current_user(request)
    if not user or user["role"] != "client":
        return None, None
    order = db.get_order(order_id)
    if not order or order["client_id"] != user["client_scope_id"]:
        return user, None
    return user, order


def _pick(value: str, allowed: tuple, default: str) -> str:
    return value if value in allowed else default


@router.get("/account/orders/{order_id}/instructions", response_class=HTMLResponse)
def edit_page(request: Request, order_id: str):
    user, order = _own_order(request, order_id)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not order or order["status"] not in EDITABLE:
        return RedirectResponse(f"/account/orders/{order_id}" if order else "/account/home", status_code=303)
    return A.templates.TemplateResponse(request, "order_instructions.html", {"user": user, "order": order})


@router.post("/account/orders/{order_id}/instructions")
async def save(request: Request, order_id: str):
    user, order = _own_order(request, order_id)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not order or order["status"] not in EDITABLE:
        return RedirectResponse(f"/account/orders/{order_id}" if order else "/account/home", status_code=303)
    form = await request.form()
    handling = db.CONTENT_HANDLING_OPTIONS
    db.set_job_instructions(
        order_id, speaker_ids=bool(form.get("instr_speaker_ids")),
        verbatim_level=_pick(str(form.get("instr_verbatim_level", "")), db.VERBATIM_LEVELS, "clean_read"),
        transcribe_lyrics=bool(form.get("instr_transcribe_lyrics")), use_italics=bool(form.get("instr_use_italics")),
        existing_subs=order["instr_existing_subs"] or "ignore",
        no_audio=_pick(str(form.get("instr_no_audio", "")), handling, "tag"),
        wrong_language=_pick(str(form.get("instr_wrong_language", "")), handling, "tag"),
        instrumental_only=order["instr_instrumental_only"] or "tag",
        notes=str(form.get("instr_notes", "")).strip()[:2000] or None, style_guide_path=order["style_guide_path"],
        style_guide_filename=order["style_guide_filename"])
    saved = quote("Saved. Your instructions are updated.")
    return RedirectResponse(f"/account/orders/{order_id}/pay?notice={saved}", status_code=303)
