"""An email to staff when speech recognition gives a customer a very poor transcript, so it can be looked into.

A transcript is judged when its job finishes, from what the recogniser itself reported, with limits set from real
orders: good transcripts had a mean line confidence of 0.68 or more, under a quarter of lines below 0.6 and under a
tenth of lines repeated; the poor ones that prompted this had a mean of 0.42 to 0.46, about 70% of lines below 0.6 and
about 30% repeated lines (a recogniser that is guessing tends to loop). A transcript with next to no words for the
length of the recording is poor in a different way, and is caught too (one provider once returned blank text for a
two-hour file, and it was delivered).

Only a transcript made by speech recognition for this order is judged: not one reused from an earlier order and not
one typed by a person. Each order is reported once, however many times it is retried. Transkriptor reports no
confidence at all (a fixed 0.90), so for it only the blank-text and repeated-line checks apply. The email is only a
heads-up: the order is delivered exactly as before.
"""
from __future__ import annotations

import collections
import os

from . import db, notifications

LOW_CONFIDENCE_MEAN = 0.55          # the recogniser's own average belief in its lines
LOW_CONFIDENCE_SHARE = 0.5          # the share of lines it was below 0.6 on
REPEAT_SHARE = 0.2                  # lines that repeat an earlier line
MIN_WORDS_PER_MINUTE = 10           # a recording with speech in it has far more than this
MIN_LINES_FOR_SHARES = 20           # too few lines to judge a share
MIN_MINUTES_FOR_SPARSE = 2.0
NO_CONFIDENCE = ("transkriptor",)   # providers that report a fixed placeholder, not a measured confidence
NOT_JUDGED = ("reused", "manual", "stub")


def _speech(job) -> list:
    return [s for s in (job.segments or []) if getattr(s, "segment_type", "speech") != "gap"]


def measure(job) -> dict:
    """The numbers the judgement rests on."""
    segs = _speech(job)
    texts = [(s.source_transcript or "").strip().lower() for s in segs]
    conf = [float(s.source_confidence or 0.0) for s in segs]
    minutes = max((job.source_duration_ms or 0) / 60000.0, 0.0)
    words = sum(len(t.split()) for t in texts)
    counts = collections.Counter(t for t in texts if t)
    return {
        "lines": len(segs), "minutes": minutes, "words": words,
        "words_per_minute": words / minutes if minutes else 0.0,
        "mean_confidence": sum(conf) / len(conf) if conf else 0.0,
        "low_share": sum(1 for x in conf if x < 0.6) / len(conf) if conf else 0.0,
        "repeat_share": sum(v - 1 for v in counts.values() if v > 1) / len(segs) if segs else 0.0,
    }


def problems(job, provider: str) -> list[str]:
    """Why this transcript looks very poor (empty when it does not)."""
    provider = (provider or "").split(",")[0].replace("chain:", "")
    if provider in NOT_JUDGED:
        return []
    m = measure(job)
    found = []
    if m["minutes"] >= MIN_MINUTES_FOR_SPARSE and m["words_per_minute"] < MIN_WORDS_PER_MINUTE:
        found.append(f"almost no text: {m['words']} words in {m['minutes']:.0f} minutes")
    if m["lines"] >= MIN_LINES_FOR_SHARES:
        if provider not in NO_CONFIDENCE:
            if m["mean_confidence"] < LOW_CONFIDENCE_MEAN:
                found.append(f"the recogniser was unsure of most of it: mean confidence {m['mean_confidence']:.2f}")
            if m["low_share"] >= LOW_CONFIDENCE_SHARE:
                found.append(f"{m['low_share']:.0%} of lines were below 0.6 confidence")
        if m["repeat_share"] >= REPEAT_SHARE:
            found.append(f"{m['repeat_share']:.0%} of lines repeat an earlier line, so it was probably guessing")
    return found


def _first_time(order_id: str) -> bool:
    """True once per order: the marker that keeps a retried order from sending a second email."""
    conn = db.get_conn()
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS asr_quality_alerts "
                     "(order_id TEXT PRIMARY KEY, sent_at REAL NOT NULL)")
        cur = conn.execute("INSERT OR IGNORE INTO asr_quality_alerts (order_id, sent_at) "
                           "VALUES (?, strftime('%s','now'))", (order_id,))
        conn.commit()
        return cur.rowcount == 1
    finally:
        conn.close()


def _body(order, why: list[str], m: dict, provider: str) -> str:
    owner = db.get_user(order["client_id"])
    base = os.environ.get("KAULI_PUBLIC_BASE_URL", "").rstrip("/")
    lines = [
        f"Speech recognition gave a very poor transcript for order {order['id']}.",
        "What looked wrong:\n" + "\n".join(f"- {w}" for w in why),
        f"Provider: {provider}. Language: {order['source_lang']}. File: {order['original_filename'] or 'unknown'}. "
        f"Length: {m['minutes']:.0f} minutes. Customer: {owner['email'] if owner else 'unknown'}.",
        f"Measured: {m['lines']} lines, {m['words_per_minute']:.0f} words a minute, mean confidence "
        f"{m['mean_confidence']:.2f}, {m['low_share']:.0%} of lines below 0.6, {m['repeat_share']:.0%} repeated.",
        f"Open it: {base}/staff/orders/{order['id']}",
        "To redo it, switch the speech recognition provider on that page. Choosing another provider now "
        "transcribes the audio again and keeps the earlier transcript as a backup file.",
    ]
    return "\n\n".join(lines)


def check(order, job) -> bool:
    """Email staff once if this finished order's transcript is very poor. True when an email was sent."""
    provider = (job.providers or {}).get("asr") or order["asr"] or ""
    why = problems(job, provider)
    if not why or not _first_time(order["id"]):
        return False
    notifications.notify_staff(f"Kauli: very poor transcript on order {order['id'][:8]} ({provider})",
                               _body(order, why, measure(job), provider), sender_name="Kauli Operations")
    return True
