"""What a client sees of the original-language text.

Sometimes staff type the source text only as a working aid for the translation (Swahili typed for Kikuyu audio, say)
and it should not reach the client. Staff switch "hide the original text from the client" on for that order; the client
then sees, downloads, shares and exports the final translation only. Staff always see everything. The switch is a flag
per order, off by default."""
from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, transcript_export

router = APIRouter()
A = None


def register(app_module) -> None:
    global A
    A = app_module
    app_module.templates.env.globals["client_hides_source"] = hidden
    app_module.app.include_router(router)


def _key(order) -> str:
    return f"hide_source_{order['id']}"


def hidden(order, user=None) -> bool:
    """True when this order's original-language text is kept from the client (never from staff)."""
    if user is not None and user["role"] == "staff":
        return False
    return db.get_flag(_key(order), "") == "1"


def side(order, requested: str = "source", user=None) -> str:
    """Which side of the transcript to hand over: the translation when the original is hidden, else what was asked."""
    if hidden(order, user):
        return "target"
    return requested if requested in ("source", "target") else "source"


def single_language(order) -> bool:
    """One text column for the client: a transcription, the same language both ways, or the original hidden."""
    return order["service_level"] == "transcribe" or order["source_lang"] == order["target_lang"] or hidden(order)


def export_txt(job, title: str, order, user=None) -> bytes:
    return transcript_export.to_txt(job, title, side=side(order, "source", user))


def export_docx(job, title: str, order, user=None) -> bytes:
    return transcript_export.to_docx(job, title, side=side(order, "source", user))


@router.post("/staff/orders/{order_id}/client-source")
def staff_client_source(request: Request, order_id: str, hide: str = Form("0")):
    """Staff: hide (or show again) the original-language text from this order's client."""
    user = A.current_user(request)
    if not user or user["role"] != "staff":
        return RedirectResponse("/login")
    order = db.get_order(order_id)
    if not order:
        return HTMLResponse("Order not found.", status_code=404)
    db.set_flag(_key(order), "1" if hide == "1" else "0", by=user["id"])
    word = "hidden+from" if hide == "1" else "shown+to"
    said = f"The original-language text is now {word.replace('+', ' ')} the client."
    db.create_message(order_id, user["id"], "internal", said)
    return RedirectResponse(f"/staff/orders/{order_id}/editor?notice=Original+text+{word}+the+client.", status_code=303)
