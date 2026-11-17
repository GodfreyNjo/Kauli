"""Small wording helpers for what customers read: a recogniser's speaker label becomes a name a person would write."""
from __future__ import annotations

import re

_MACHINE = re.compile(r"^(?:SPK|SPEAKER|SPEAKER_|S)[_ -]?(\d+)$", re.I)


def speaker_name(label) -> str:
    """"SPK_1" -> "Speaker 1", "SPEAKER_00" -> "Speaker 1" (zero-based labels count from one). A typed name is kept."""
    text = str(label or "").strip()
    m = _MACHINE.match(text)
    if not m:
        return text
    n = int(m.group(1))
    zero_based = text.upper().startswith("SPEAKER_") and m.group(1).startswith("0")
    return f"Speaker {n + 1 if zero_based else n}"


def delivery_estimate(order) -> str:
    """When the customer can expect the result, from the same deadline formula staff work to (tat.compute_deadlines)."""
    from . import tat
    try:
        tier, service = order["review_tier"], order["service_level"] or "transcribe"
        minutes, plan, rush = float(order["duration_minutes"] or 0), order["tier"] or "free", bool(order["is_rush"])
    except (KeyError, IndexError, TypeError, ValueError):
        return ""
    if tier not in ("human", "studio"):
        return "Ready in minutes after you pay."
    hours = tat.compute_deadlines(plan, service, minutes, rush=rush)["client_tat_hours"]
    if hours <= 24:
        return f"Ready within about {max(1, round(hours))} hours after you pay, checked by an editor."
    return f"Ready within about {max(2, round(hours / 24))} days after you pay, checked by an editor."
