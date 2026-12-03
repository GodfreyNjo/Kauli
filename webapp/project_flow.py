"""Where a project stands, from an accepted quote to a client who has had the work and said how it went."""
from __future__ import annotations

from . import sales_db, sales_documents

# key -> (what the client sees, the fact that completes it)
STEPS = (
    ("agreement", "Sign the services agreement", "agreement_at"),
    ("deposit", "Pay to start", "deposit_at"),
    ("materials", "Send us your files", "materials_at"),
    ("production", "We dub, check and mix", "delivered_at"),
    ("review", "Check your delivery", "accepted_at"),
    ("final", "Pay the balance", "final_at"),
    ("feedback", "Tell us how we did", "feedback_at"),
)


def current(project: dict) -> str:
    """The first step not yet done, or "done"."""
    return next((key for key, _label, fact in STEPS if not project[fact]), "done")


def steps(project: dict) -> list[dict]:
    now = current(project)
    return [{"key": key, "label": label, "done": bool(project[fact]), "now": key == now}
            for key, label, fact in STEPS]


def money(quote: dict) -> dict:
    """What is paid to start and what is left, worked out from the quote."""
    ctx = sales_documents.context(quote)
    deposit = round(ctx["grand_total"] * ctx["deposit_percent"] / 100, 2)
    return {"total": ctx["grand_total"], "deposit": deposit, "balance": round(ctx["grand_total"] - deposit, 2),
            "how": ctx["payment_details"]}


def quote_of(project: dict) -> dict:
    return sales_db.get_quote(project["quote_id"])
