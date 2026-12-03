"""A version of a demo is an ordinary dubbing job on the short clip, owned by the staff member who made it: it goes
through the same steps and editors as paid work, costs the prospect nothing and sends them nothing."""
from __future__ import annotations

import uuid
from pathlib import Path

from . import db, provider_health, worker

# a demo level -> (review route, whether it gets the premium voice)
LEVELS = {"instant": ("ai", False), "reviewed": ("human", False), "professional": ("human", True),
          "studio": ("human", True)}


def _voice_provider(app, source: str, target: str, premium: bool) -> str:
    if premium and app._elevenlabs_configured() and target in app._studio_languages():
        return "elevenlabs"
    chosen = provider_health.default_for("tts", source, target)
    if chosen:
        return chosen
    if target == "sw":
        return "azure"
    return "azure" if provider_health.blocked("piper") and provider_health.usable("azure") else "piper"


def create(app, demo: dict, level: str, staff_id: str, voice_id: str = "") -> str:
    """Start one version. Raises ValueError with a plain reason when the languages cannot be dubbed."""
    review, premium = LEVELS[level]
    source, target = demo["source_lang"], demo["target_lang"]
    if source in app.MANUAL_TRANSCRIPTION_LANGUAGES and review == "ai":
        raise ValueError("This language is typed by a person, so choose a reviewed level.")
    minutes = app.probe_duration_minutes(demo["clip_path"])
    translator, problem = app._pick_mt(source, target, "claude", review, minutes=minutes)
    if problem:
        raise ValueError(problem)
    voice = _voice_provider(app, source, target, premium)
    if target == "sw" and voice == "azure" and not provider_health.usable("azure"):
        raise ValueError("Swahili dubbing needs a voice provider connected first.")
    order_id = uuid.uuid4().hex[:10]
    outdir = app.OUTPUT_DIR / order_id
    outdir.mkdir(parents=True, exist_ok=True)
    asr = app._route_asr("transkriptor", source_lang=source, free_covered=False)
    name = f"Demo - {demo['company'] or demo['client_name']} - {level}{Path(demo['clip_path']).suffix}"
    db.create_order(order_id, staff_id, name, demo["clip_path"], source, target, "enterprise", asr, translator, voice,
                    str(outdir), folder_name="Demos")
    db.set_order_billing(order_id, "dub", minutes, 0.0, addons=[], cost_breakdown={}, is_rush=False,
                         review_tier=review, billing_market="intl")
    if voice == "elevenlabs" and voice_id:
        db.set_dub_voice(order_id, f"elevenlabs:{voice_id}", job_status=None)
    worker.submit_job(order_id)
    return order_id
