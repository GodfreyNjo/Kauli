"""The route a dubbing order takes, from upload to delivery: automatic where possible, a person where needed.

A dub that a customer has paid to have checked by people (the human and studio tiers) goes through two stages:

  1. transcript   The recording is transcribed automatically, then a person makes the transcript clean in Ereri.
                  Everything that follows is built from those words, so this comes first, whatever the plan.
  2. dub          When the person approves the transcript, translation (Claude, Lara or Azure, whichever the order
                  was set up with) and the AI voices run automatically, with no one doing anything. The finished
                  draft is then loaded into KeDApp, where a person checks the dub, and finishing it sends it to
                  the customer.

An Instant AI dub has no stages and is automatic from start to finish, as the product promises: it is delivered,
labelled as AI, the moment it is made. A dub that reuses a transcript the customer already received (which a person
already made clean) skips stage 1. Where an order is in the route is kept here; the order itself still carries its
status, so every existing queue and notification keeps working.
"""
from __future__ import annotations

import time

from . import db, eleven_clones, kedapp_copy, kedapp_separate

HUMAN_TIERS = ("human", "studio")
TRANSCRIPT, DUB = "transcript", "dub"
LABELS = {TRANSCRIPT: "Transcript check", DUB: "Dub check"}
NEXT = {
    TRANSCRIPT: "A person makes the transcript clean in Ereri. Approving it starts translation and the AI voices, "
                "which run by themselves.",
    DUB: "Translated and voiced automatically. A person checks the dub in KeDApp, then finishes the job.",
}

_TABLE = ("CREATE TABLE IF NOT EXISTS dub_stages "
          "(order_id TEXT PRIMARY KEY, stage TEXT NOT NULL, changed_at REAL NOT NULL)")


def register(app_module) -> None:
    app_module.templates.env.globals["dub_stage"] = stage
    app_module.templates.env.globals["dub_stage_label"] = lambda order: LABELS.get(stage(order), "")


def _conn():
    conn = db.get_conn()
    conn.execute(_TABLE)
    return conn


def stage(order) -> str | None:
    """Where a dub is in its route (transcript or dub), or None when it is not staged."""
    if not order or order["service_level"] != "dub":
        return None
    conn = _conn()
    try:
        row = conn.execute("SELECT stage FROM dub_stages WHERE order_id = ?", (order["id"],)).fetchone()
    finally:
        conn.close()
    return row["stage"] if row else None


def _set(order_id: str, new: str) -> None:
    conn = _conn()
    try:
        conn.execute("INSERT INTO dub_stages (order_id, stage, changed_at) VALUES (?, ?, ?) "
                     "ON CONFLICT(order_id) DO UPDATE SET stage = excluded.stage, changed_at = excluded.changed_at",
                     (order_id, new, time.time()))
        conn.commit()
    finally:
        conn.close()


def wants_transcript_first(order) -> bool:
    """A human-checked dub whose transcript has not been made clean by a person yet."""
    columns = order.keys()
    reused = order["reuse_of"] if "reuse_of" in columns else None
    return order["service_level"] == "dub" and order["review_tier"] in HUMAN_TIERS and not reused


def staged(order, run):
    """The pipeline runner for this order: it stops after transcribing while the transcript waits for a person.
    Used by the worker in place of calling the pipeline directly."""
    def go(**kwargs):
        if stage(order) is None and not kwargs.get("resume") and wants_transcript_first(order):
            _set(order["id"], TRANSCRIPT)
        if stage(order) == TRANSCRIPT:
            kwargs["stop_after"] = "transcribe"
        return run(**kwargs)
    return go


def approve_transcript(order, user, submit) -> bool:
    """A person approved the transcript: move the order to the dub stage and start translation and the voices.
    `submit` starts the background job. False when the order was not waiting for its transcript."""
    if stage(order) != TRANSCRIPT:
        return False
    _set(order["id"], DUB)
    db.reset_retry_count(order["id"])
    db.update_order_status(order["id"], "queued")
    db.create_message(order["id"], user["id"], "internal",
                      "Transcript approved. Translating and voicing it now; the dub will come to KeDApp for a check.")
    submit(order["id"], resume=True)
    kedapp_copy.ensure(order)
    kedapp_separate.ensure(order)
    return True


def release_clones(order) -> int:
    """Delete the voices cloned for this dub from ElevenLabs, now it is delivered. Returns how many were removed."""
    from pathlib import Path

    from kauli.models import Job
    try:
        job = Job.load(str(Path(order["outdir"]) / "manifest.json"))
    except (OSError, ValueError, TypeError, KeyError):
        return 0
    removed = sum(1 for voice in job.speaker_clones.values() if eleven_clones.delete(voice))
    if job.speaker_clones:
        job.speaker_clones = {}
        job.speaker_voice_names = {k: v for k, v in job.speaker_voice_names.items() if not v.startswith("elevenlabs:")}
        job.save(str(Path(order["outdir"]) / "manifest.json"))
    return removed


def review_note(order) -> str:
    """What staff are being asked to do, for the notification that an order is waiting."""
    return {TRANSCRIPT: "a dub whose transcript needs checking", DUB: "a dub that is ready for its check"}.get(
        stage(order), "an order")
