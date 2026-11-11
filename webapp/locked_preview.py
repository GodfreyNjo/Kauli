"""What an order that is not yet unlocked shows: the whole page, with the words after the first 30 minutes hidden.

A locked order (the account has not chosen a plan, or the order was made with free minutes and not paid for) is read
on the same page as any other: the player, the timestamps, the speaker labels and the tools are all there. The tools
cannot be clicked, and every line that starts after minute 30 is replaced HERE, on the server, with scrambled letters
of the same shape. Blurring the real words with CSS would leave them in the page for anyone to read, so they are never
sent: not in the table, not in the captions.

  shown(job, order, is_locked)   the job as this customer may see it (the same job when nothing is locked)
  mask(job, order_id)            a copy of the job whose lines after the preview are scrambled
  hidden_share(job)              the share of the speech lines that start after the preview, 0 to 100
"""
from __future__ import annotations

import copy
import random

from . import billing

LIMIT_MS = int(billing.TRANSCRIPT_PREVIEW_MINUTES * 60 * 1000)
FINISHED = ("ready_for_delivery", "delivered")


def scramble(text: str, rng) -> str:
    """Same length and word shapes as `text`, but random letters: nothing of the real words survives."""
    return "".join(rng.choice("abcdefghijklmnopqrstuvwxyz") if ch.isalpha() else ch for ch in text)


def is_hidden(segment) -> bool:
    return getattr(segment, "segment_type", "speech") == "speech" and (getattr(segment, "start_ms", 0) or 0) >= LIMIT_MS


def mask(job, order_id: str):
    out = copy.deepcopy(job)
    rng = random.Random(f"{order_id}:preview")
    for seg in out.segments:
        if not is_hidden(seg):
            continue
        source, target = seg.source_final_text or "", seg.final_text or ""
        seg.source_transcript, seg.source_edited_transcript = scramble(source, rng), None
        seg.spoken, seg.literal, seg.edited_text, seg.selected = scramble(target, rng), "", None, "spoken"
        seg.words, seg.alternates, seg.cultural_notes, seg.notes, seg.review_reasons = [], [], None, None, []
    return out


def shown(job, order, is_locked):
    if job is None or order["status"] not in FINISHED or not is_locked(order):
        return job
    return mask(job, order["id"])


def hidden_share(job) -> int:
    speech = [s for s in (getattr(job, "segments", None) or []) if getattr(s, "segment_type", "speech") == "speech"]
    return round(100 * sum(1 for s in speech if is_hidden(s)) / len(speech)) if speech else 0
