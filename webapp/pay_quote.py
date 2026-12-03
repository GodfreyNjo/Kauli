"""The pay model applied to a real job: what is known about its level, content and client is filled in from the
project, quote and company it belongs to; staff choices come first."""
from __future__ import annotations

from . import db, pay_model, projects_db, sales_db


def _known(order) -> dict:
    """Level, content and client kind of an order, from whatever it is linked to."""
    out = {"level": "instant" if order["review_tier"] == "ai" else "reviewed", "content": "other",
           "client": "individual"}
    project = next((p for p in projects_db.everything() if order["id"] in p["order_ids"]), None)
    quote = sales_db.get_quote(project["quote_id"]) if project else None
    if quote:
        items = [line["item"] for line in quote["lines"]]
        out["level"] = "studio" if any(i.startswith("studio") for i in items) else items[0] if items else out["level"]
        asked = sales_db.inquiry_for(quote["lead_id"]) if quote["lead_id"] else None
        out["content"] = (asked or {}).get("content_type") or out["content"]
        out["client"] = "studio_client" if out["content"] in ("film_tv", "reality") else "business"
    else:
        owner = db.get_user(order["client_id"])
        email = (owner["email"] or "").lower() if owner else ""
        if email and any(c["contact_email"] == email for c in sales_db.list_companies()):
            out["client"] = "business"
    return out


def for_job(app, order, role: str, chosen: dict) -> dict:
    """The suggested rate for this role on this order, with what it was worked out from.

    `chosen` may hold difficulty (a key of pay_model.DIFFICULTY), level, content and client; anything missing or
    unknown is worked out from the job."""
    facts = _known(order)
    for name, table in (("level", pay_model.LEVELS), ("content", pay_model.CONTENT), ("client", pay_model.CLIENTS)):
        if chosen.get(name) in table:
            facts[name] = chosen[name]
        elif facts[name] not in table:
            facts[name] = next(iter(table))
    job = app._load_job(order)
    found = pay_model.features(job, order["source_lang"]) if job else {
        "speakers": 1, "words_per_minute": 0, "confidence": None, "language": order["source_lang"]}
    if chosen.get("difficulty") in pay_model.DIFFICULTY:
        label, score = pay_model.DIFFICULTY[chosen["difficulty"]]
        reasons = [f"set by you as {label.lower()}"]
    else:
        score, reasons = pay_model.difficulty(found, facts["content"])
    facts["difficulty"] = score
    rate = pay_model.suggest(role, score, facts["level"], facts["content"], facts["client"])
    return {"rate": rate, "why": pay_model.explain(role, facts, reasons), **facts}
