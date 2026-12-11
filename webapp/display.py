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


# a format word some apps put before the real extension: "clip-mp4.mp4", "talk_mp3.mp3", "call-mp4.m4a"
_FORMAT_WORD = re.compile(r"[-_. ](?:mp4|m4a|m4v|mp3|wav|mov|webm|ogg|oga|opus|aac|flac|mkv|avi|3gp|amr|wma)$", re.I)


def clean_file_name(name) -> str:
    """The file name without the format repeated: "3080fB2EUS4r-mp4.mp4" -> "3080fB2EUS4r.mp4". No name stays None."""
    if name is None:
        return None
    text = str(name).strip()
    stem, dot, ext = text.rpartition(".")
    if not dot or not stem or not ext.isalnum() or len(ext) > 5:
        return text
    cleaned = _FORMAT_WORD.sub("", stem).rstrip(" -_.")
    return f"{cleaned}.{ext}" if cleaned else text


def tidy_order_file_names(conn) -> int:
    """Orders saved before names were cleaned: the same rule, once, at start-up. How many were changed."""
    try:
        return _tidy(conn)
    finally:
        conn.close()


def _tidy(conn) -> int:
    rows = conn.execute("SELECT id, original_filename FROM orders WHERE original_filename LIKE '%.%.%' "
                        "OR original_filename LIKE '%-%.%' OR original_filename LIKE '%\\_%.%' ESCAPE '\\'").fetchall()
    changed = [(clean_file_name(name), oid) for oid, name in rows if name and clean_file_name(name) != name]
    conn.executemany("UPDATE orders SET original_filename = ? WHERE id = ?", changed)
    conn.commit()
    return len(changed)


def short_name(name, limit: int = 28) -> str:
    """A long file name cut to its first part, keeping the extension (and without the format repeated).

    "1f3a8a4eb90b…B8HDwq-mp4.m4a" -> "1f3a8a4eb90b5c7e53dcbcc….m4a".

    Lists show this; the full name stays in the title attribute and on the order page.
    """
    text = clean_file_name(str(name or ""))
    if len(text) <= limit:
        return text
    stem, dot, ext = text.rpartition(".")
    tail = f".{ext}" if dot and stem and 0 < len(ext) <= 5 and ext.isalnum() else ""
    return text[: limit - len(tail) - 1].rstrip(" -_.") + "…" + tail


# Instant AI: seconds of processing per audio-minute when there is too little history to learn from (a margin above
# what the providers usually take), plus a fixed start-up allowance.
AI_SECONDS_PER_MINUTE = {"transcribe": 15.0, "translate": 22.0, "dub": 60.0}
AI_STARTUP_SECONDS = 60.0
_AI_CACHE: dict = {"at": 0.0, "rates": {}}


def _ai_rates(now: float) -> dict:
    """Seconds per audio-minute that 4 in 5 recent Instant AI orders finished within, per service, from the orders
    table: only orders with nothing to pay (their clock starts when they are placed) and under three hours (a stuck
    order says nothing about speed). Learned again every 15 minutes; a service with fewer than 8 orders keeps the
    default. Returns {service: seconds per minute}."""
    import time as _time
    from . import db
    if now - _AI_CACHE["at"] < 900:
        return _AI_CACHE["rates"]
    rates = dict(AI_SECONDS_PER_MINUTE)
    try:
        conn = db.get_conn()
        rows = conn.execute(
            "SELECT service_level, duration_minutes, created_at, status_changed_at FROM orders "
            "WHERE review_tier = 'ai' AND status IN ('ready_for_delivery', 'delivered') "
            "AND COALESCE(cost_usd, 0) = 0 AND duration_minutes > 0.2 "
            "AND created_at > ?", (now - 90 * 86400,)).fetchall()
        conn.close()
    except Exception:  # noqa: BLE001 - an estimate must never break a page
        rows = []
    by: dict = {}
    for r in rows:
        took = float(r["status_changed_at"] or 0) - float(r["created_at"] or 0)
        if 0 < took < 3 * 3600:
            per_minute = max(1.0, took - AI_STARTUP_SECONDS) / r["duration_minutes"]
            by.setdefault(r["service_level"] or "transcribe", []).append(per_minute)
    for service, values in by.items():
        if len(values) >= 8:
            values.sort()
            rates[service] = max(5.0, values[int(0.8 * (len(values) - 1))])
    _AI_CACHE.update(at=now or _time.time(), rates=rates)
    return rates


def _ai_words(minutes: float) -> str:
    for limit in (5, 10, 15, 30):
        if minutes <= limit:
            return f"in about {limit} minutes"
    if minutes <= 60:
        return "within about an hour"
    return f"within about {int(-(-minutes // 60))} hours"


def _human_words(hours: float) -> str:
    """Rounded up, never down, the way the leading services quote it."""
    if hours <= 12:
        return "within 12 hours"
    if hours <= 24:
        return "within 24 hours"
    return f"within {int(-(-hours // 24))} days"


def delivery_estimate(order, now: float | None = None, paid: bool = False) -> str:
    """This order's own delivery time, in the words the payment page and the order page show.
    Instant AI: learned from how long recent Instant AI orders really took, for this length and service.
    Human review: the client-facing deadline staff work to (tat.compute_deadlines), rounded up."""
    import time as _time
    from . import tat
    try:
        tier, service = order["review_tier"], order["service_level"] or "transcribe"
        minutes, plan, rush = float(order["duration_minutes"] or 0), order["tier"] or "free", bool(order["is_rush"])
    except (KeyError, IndexError, TypeError, ValueError):
        return ""
    if tier not in ("human", "studio"):
        rate = _ai_rates(now or _time.time()).get(service, AI_SECONDS_PER_MINUTE.get(service, 20.0))
        when = _ai_words((AI_STARTUP_SECONDS + rate * max(minutes, 0.5)) / 60)
        return f"Ready {when}." if paid else f"Ready {when} after you pay."
    hours = tat.compute_deadlines(plan, service, minutes, rush=rush)["client_tat_hours"]
    return f"Ready {_human_words(hours)}{'' if paid else ' after you pay'}, checked by an editor."
