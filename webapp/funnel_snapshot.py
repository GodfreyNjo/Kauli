"""The detailed snapshot under "What happened" in the sign-up analysis: what one customer who has not paid actually did.

Every order with its language, length, service, review type, add-ons, price and status; their payment attempts; their
uploads; how they signed in; and which emails they already got. Staff read it to decide what to say, so it only states
what the records show."""
from __future__ import annotations

import json
import sys
from datetime import datetime

from . import billing

STATUS_WORDS = {
    "pending_payment": "Waiting for payment", "awaiting_review": "In staff review", "queued": "Queued",
    "processing": "Being processed", "ready_for_delivery": "Result ready", "returned_to_client": "Result ready",
    "delivered": "Delivered", "completed": "Completed", "failed": "Failed", "cancelled": "Cancelled",
}
SIGNIN_WORDS = {"password": "email and password", "google_oauth": "Google", "google_one_tap": "Google one-tap",
                "magic_link": "email link"}
EMAIL_WORDS = {"welcome": "welcome", "inactivity_nudge": "first-upload reminder", "staff_followup": "staff follow-up",
               "first_payment": "first payment"}


def _language(code) -> str:
    names = getattr(sys.modules.get("webapp.app"), "LANGUAGE_NAMES", None) or {}
    return str(names.get(code) or code or "?")


def _when(ts, now: float) -> str:
    if not ts:
        return ""
    hours = max(0, int((now - ts) // 3600))
    ago = f"{hours} h ago" if hours < 48 else f"{hours // 24} days ago"
    return f"{datetime.fromtimestamp(ts).strftime('%d %b %H:%M').lstrip('0')} ({ago})"


def _addons(raw) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        keys = list(data) if isinstance(data, (dict, list)) else [str(data)]
    except (TypeError, ValueError):
        keys = [k.strip() for k in str(raw).split(",") if k.strip()]
    return [str((billing.ADDONS.get(k) or {}).get("name") or k).split(" (")[0] for k in keys]


def _price(o: dict) -> str:
    cost = o.get("cost_usd")
    if o.get("is_free_preview") and not cost:
        return "Free preview (covered by free minutes)"
    return f"${cost:.2f}" if cost else "No price recorded"


def order_snapshot(o: dict, now: float) -> dict:
    src, dst = _language(o.get("source_lang")), _language(o.get("target_lang"))
    service = (billing.SERVICE_LEVELS.get(o.get("service_level") or "") or {}).get("name") or "Service not recorded"
    tier = (billing.REVIEW_TIERS.get(o.get("review_tier") or "") or {}).get("name") or "Review type not recorded"
    mins = o.get("duration_minutes")
    chips = [f"{src} to {dst}" if dst != src else f"{src} (same language)",
             f"{mins:.1f} min" if mins else "Length not recorded", service, tier, _price(o)]
    if o.get("is_rush"):
        chips.append("Rush")
    chips += _addons(o.get("addons"))
    status = STATUS_WORDS.get(o.get("status"), str(o.get("status") or "").replace("_", " "))
    return {"file": o.get("original_filename") or "(no name)", "chips": chips, "status": status,
            "placed": _when(o.get("created_at"), now), "error": (o.get("error") or "")[:120]}


def _payment_line(pays: list[dict]) -> str:
    real = [p for p in pays if p.get("plan") != "trial_verification"]
    unlock = [p for p in pays if p.get("plan") == "trial_verification"]
    parts = []
    if real:
        failed = sum(1 for p in real if p["status"] == "failed")
        how = ", ".join(sorted({str(p.get("provider") or "?") for p in real}))
        parts.append(f"{len(real)} payment attempt(s) ({failed} failed) via {how}")
    if unlock:
        parts.append("$1 unlock: " + ", ".join(sorted({p["status"] for p in unlock})))
    return "; ".join(parts) or "No payment attempts"


def _email_line(messages: list[dict]) -> str:
    counts: dict[str, int] = {}
    for m in messages:
        counts[m["kind"]] = counts.get(m["kind"], 0) + 1
    return ", ".join(f"{n} x {EMAIL_WORDS.get(k, k)}" for k, n in counts.items()) or "No emails sent yet"


def _upload_line(f: dict) -> str:
    line = f"{f['uploads_ok']} file(s) uploaded"
    if f["uploads_bad"]:
        why = "; ".join(sorted({str(b) for b in f["uploads_bad"]})[:2])
        line += f", {len(f['uploads_bad'])} rejected ({why})"
    return line


def snapshot(f: dict, now: float) -> dict:
    """f is funnel_audit._client_facts for this customer."""
    how = SIGNIN_WORDS.get(f["signup_method"], f["signup_method"] or "unknown")
    facts = [
        ("Signed up with", f"{how}; {f['logins']} sign-in(s)"),
        ("Order form", f"reached {len(f['wizard'])} step(s)" if f["wizard"] else "never opened"),
        ("Uploads", _upload_line(f)),
        ("Payments", _payment_line(f["payments"])),
        ("Emails sent", _email_line(f["messages"])),
    ]
    return {"orders": [order_snapshot(o, now) for o in f["orders"]], "facts": [{"k": k, "v": v} for k, v in facts]}
