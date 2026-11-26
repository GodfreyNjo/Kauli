"""Runs the real kauli pipeline in a background thread and syncs order status.

Deliberately reuses kauli.pipeline.run() unchanged rather than reimplementing
anything - this webapp is a UI on top of the existing engine, not a parallel
pipeline. One job at a time (this laptop, no GPU) is intentional; a real
task queue (Celery/RQ/Redis BullMQ/SQS) is explicitly a "not yet" per the
roadmap's tech stack section - that needs real infrastructure this local
prototype doesn't have. What's still worth having without it: bounded
retries for a transient-looking failure, and a dead-letter state instead of
either silently giving up after one try or retrying a genuinely broken file
forever and clogging the queue - the same protection a real message queue's
DLQ gives you, built on SQLite + threading instead of Redis/SQS.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from kauli.pipeline import run as kauli_run  # noqa: E402
from kauli.models import Job  # noqa: E402
from kauli import screen_text  # noqa: E402
from kauli.subtitles import to_vtt  # noqa: E402
from . import account_hub, db, lifecycle, logging_setup, mailer, notifications, provider_health  # noqa: E402
from . import dub_flow, transcript_alerts, transcript_reuse  # noqa: E402
from . import order_emails  # noqa: E402

log = logging_setup.get_logger("worker")

# Set by app.py at import time (this module can't import app.py - circular).
# Called with the order row after an instant-AI order is delivered, to do
# what staff_approve does for a human-approved one: fire the client's
# order.ready webhook and kick off any burned-caption/dubbed-video render.
ai_order_ready_hook = None

MAX_RETRIES = 2
RETRY_BACKOFF_S = (5, 20)  # delay before retry attempt 1, then attempt 2

# Only set when there's a real public URL to link to (see .env.example) -
# this module runs on a background thread with no HTTP request to build
# one from, unlike everywhere else in the app that derives it from
# request.base_url. Left unset (the honest default for "still a local
# prototype"), the client email below just doesn't include a link and
# says to log in instead - never a fabricated/broken URL.
PUBLIC_BASE_URL = os.environ.get("KAULI_PUBLIC_BASE_URL", "").rstrip("/")

# Same contact details app.py's onboarding messages already use -
# duplicated here rather than imported (app.py imports this module, so
# the reverse would be circular), not second real values to keep in sync
# by hand.
CONTACT_EMAIL = "hello@kauli-forgemedia.com"
TEAM_NAME = "Kauli Team"                  # how every customer email is signed


def notify_client_order_ready(order, base_url: str | None = None) -> None:
    """Real email the moment an order actually becomes ready - called both
    from here (fully automatic, no flags needed) and from app.py's
    staff_approve (a human cleared it out of review). base_url lets a
    caller with a real request build a working link; falls back to
    PUBLIC_BASE_URL, then to no link at all."""
    dub_flow.release_clones(order)           # a voice cloned for this dub is deleted once it is delivered
    if not mailer.email_configured():
        return
    client = db.get_user(order["client_id"])
    if not client:
        return
    link_base = (base_url or PUBLIC_BASE_URL or "").rstrip("/")
    link = f"{link_base}/account/orders/{order['id']}" if link_base else None
    name = (client["display_name"] or client["email"].split("@")[0]).strip()
    subject, body, inner = order_emails.ready(order, name, link)       # what is ready, the facts, one button
    html = mailer.wrap_email_html(inner, title=order_emails.title(order), image=order_emails.ART, signoff=order_emails.SIGNOFF,
                                  cta_text=order_emails.button(order) if link else None,
                                  cta_url=link, base_url=link_base)
    mailer.send_as("orders", client["email"], subject, html, body)
    db.create_notification(client["id"], "order_ready", f"{order['original_filename']} is ready",
                            link=f"/account/orders/{order['id']}")


def notify_staff_needs_review(order) -> None:
    what = dub_flow.review_note(order)
    notifications.notify_staff(
        f"Kauli: {what} is waiting",
        f"Order {order['id']} ({order['original_filename']}) finished processing: {what}. It is waiting "
        f"in the review queue before it can go to the client.\n\nReview on /staff/jobs.",
    )
    db.notify_all_staff("needs_review", f"{order['original_filename']} is ready for review",
                         link=f"/staff/orders/{order['id']}")


def notify_staff_dead_letter(order, error: str) -> None:
    notifications.notify_staff(
        "Kauli: an order failed and needs attention",
        f"Order {order['id']} ({order['original_filename']}) failed after {MAX_RETRIES} retries "
        f"and is now dead-lettered - it will NOT retry again on its own.\n\n"
        f"Error: {error}\n\nSee /staff/orders/{order['id']} to retry or investigate.",
    )
    db.notify_all_staff("dead_letter", f"{order['original_filename']} failed and needs attention",
                         link=f"/staff/orders/{order['id']}")


def _refund_undelivered_elevenlabs_addons(order, job) -> None:
    """A customer who paid for an ElevenLabs add-on and did not get it (the premium voice fell back to the
    standard one, or the audio clean-up was skipped) is credited that add-on's charge, once, as prepaid
    credit - they never pay for what they did not get."""
    providers = getattr(job, "providers", None) or {}
    delivered = {"premium_voice": providers.get("tts", "elevenlabs") == "elevenlabs",
                 "audio_cleanup": providers.get("audio_cleanup") == "elevenlabs",
                 "premium_asr": providers.get("asr") == "elevenlabs-scribe"}
    for key, ok in delivered.items():
        if ok or not db.order_has_addon(order, key):
            continue
        column = f"{key}_refunded_at"
        if order[column]:
            continue
        try:
            lines = json.loads(order["cost_breakdown_json"] or "{}").get("addons", [])
            amount = sum(line["cost_usd"] for line in lines if line.get("key") == key)
        except (ValueError, TypeError, KeyError):
            continue
        if amount > 0 and db.mark_addon_refunded(order["id"], key):
            from . import billing
            db.add_wallet_credits(order["client_id"], billing.usd_to_credits(amount))
            log.info("elevenlabs add-on not delivered - credited back", extra={"job_id": order["id"]})


def _order_gone(order_id: str, exc: Exception) -> bool:
    """True when the order was removed while it ran (a cancelled free try, or an order the customer deleted): its
    files went with it, so there is nothing to retry and no provider to blame. Otherwise: try the next provider."""
    if db.get_order(order_id) is None:
        log.info("order removed while processing, stopping", extra={"job_id": order_id})
        return True
    _auto_switch_provider(order_id, exc)
    return False


def _auto_switch_provider(order_id: str, exc: Exception) -> None:
    """A provider ran out of quota or went down: point the order at the next connected one before its retry, and tell staff."""
    try:
        order = db.get_order(order_id)
        switched = provider_health.auto_switch(order, str(exc))
        if switched:
            kind, old, new = switched
            names = provider_health.NAMES
            log.warning("provider failed, switched automatically", extra={"job_id": order_id, "step": kind, "from": old, "to": new})
            db.notify_all_staff("provider_switched", f"{order['original_filename']}: {names.get(old, old)} failed, switched to {names.get(new, new)}",
                                link=f"/staff/orders/{order_id}")
    except Exception:  # noqa: BLE001 - this is a helper; the normal retry runs either way
        log.warning("automatic provider switch failed", extra={"job_id": order_id}, exc_info=True)


_VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def _look_for_screen_text(order) -> None:
    """For a video: find the stretches where it has its own text or a graphic at the bottom, beside the order, never in front of it, then
    redo the positioned caption file so the captions keep clear of them (see kauli/screen_text.py)."""
    try:
        path = order["audio_path"] or ""
        if Path(path).suffix.lower() not in _VIDEO_SUFFIXES or not Path(path).exists():
            return
        outdir, lang = order["outdir"], order["target_lang"]

        def rewrite(ranges):
            vtt = Path(outdir) / f"subs_{lang}.vtt"
            if not ranges or not vtt.exists():
                return
            from kauli.models import Job as _Job
            job = _Job.load(str(Path(outdir) / "manifest.json"))
            job.top_ranges = ranges
            vtt.write_text(to_vtt(job), encoding="utf-8")
        screen_text.analyse_in_background(path, outdir, then=rewrite)
    except Exception:  # noqa: BLE001 - captions simply stay at the bottom
        log.warning("screen text analysis not started", extra={"job_id": order["id"]}, exc_info=True)


def _run_job(order_id: str, is_retry: bool = False) -> None:
    order = db.get_order(order_id)
    if not order:
        log.warning("job started for missing order", extra={"job_id": order_id})
        return
    db.update_order_status(order_id, "processing")
    db.set_processing_stage(order_id, "prepare")
    log.info("job started", extra={"job_id": order_id, "user_id": order["client_id"], "is_retry": is_retry})
    if not is_retry:
        try:
            lifecycle.order_received(order)                       # "we have your order", from Kauli Orders
        except Exception:  # noqa: BLE001 - an email must never hold up the work
            log.warning("order confirmation failed", extra={"job_id": order_id}, exc_info=True)
    resume = is_retry
    if not is_retry and "reuse_of" in order.keys() and order["reuse_of"]:
        try:
            if transcript_reuse.seed_manifest(order):          # start from the transcript already delivered: no second round of recognition
                resume = True
                log.info("transcript reused", extra={"job_id": order_id, "from_order": order["reuse_of"]})
        except Exception:  # noqa: BLE001 - if the earlier transcript cannot be used, the order simply runs in full
            log.warning("transcript reuse failed, running in full", extra={"job_id": order_id}, exc_info=True)
    try:
        dub_flow.staged(order, kauli_run)(
            audio_path=order["audio_path"],
            outdir=order["outdir"],
            asr=order["asr"],
            mt=order["mt"],
            tts=order["tts"],
            source_lang=order["source_lang"],
            target_lang=order["target_lang"],
            # a premium-voice order carries its chosen ElevenLabs voice as "elevenlabs:<voice id>"
            voice_id=((order["dub_voice"] or "").split(":", 1)[1]
                      if order["tts"] == "elevenlabs" and (order["dub_voice"] or "").startswith("elevenlabs:") else None),
            clean_audio=db.order_has_addon(order, "audio_cleanup"),
            # "Identify speakers" at no extra charge: Scribe's speaker timing is about $0.004 a minute
            label_speakers=bool(order["instr_speaker_ids"]) and bool(os.environ.get("ELEVENLABS_API_KEY"))
                           and order["asr"] != "elevenlabs-scribe"      # Studio's recogniser labels speakers itself
                           and os.environ.get("KAULI_SPEAKER_LABELS", "1") != "0",
            verbose=False,
            # Real cost bug this fixes: a retry used to always re-run ASR/MT
            # from scratch even when the FAILED attempt's own manifest
            # already had a real, correct transcript and translation sitting
            # on disk - re-billing a paid ASR provider (Transkriptor, per
            # minute) for the whole file again just because a LATER stage
            # (TTS/mix) is what actually failed. resume=True only on a
            # retry (never the original attempt) tells kauli.pipeline.run
            # to reuse whatever real work is already in that manifest,
            # per segment - see that function's own docstring.
            resume=resume, skip_tts=order["service_level"] != "dub",                 # only a dub needs a voice
            on_stage=lambda key: db.set_processing_stage(order_id, key),
            fix_text=account_hub.vocabulary_fixer(order["client_id"]),
        )
        manifest_path = Path(order["outdir"]) / "manifest.json"
        job = Job.load(str(manifest_path))
        _refund_undelivered_elevenlabs_addons(order, job)
        try:
            provider_health.note_job_fallbacks(job)
            transcript_alerts.check(order, job)       # a very poor transcript: staff get an email
        except Exception:  # noqa: BLE001 - bookkeeping and heads-ups must never fail a finished order
            pass
        # Every order waits for an explicit staff sign-off in Ereri
        # ("Approve & mark ready for delivery") before a client ever sees
        # it as ready - no auto-bypass, even when the AI drafted it with
        # zero flagged segments. This used to skip straight to
        # ready_for_delivery when flagged_count was 0, which meant some
        # orders reached the client without a real human ever looking at
        # them - directly contradicting "every order human-reviewed"
        # everywhere that's said (the FAQ, the blog, the marketing site).
        # flagged_count/content_safety_flagged still matter for how the
        # order is presented in the review queue, just not for whether
        # review happens at all. The ONE exception is the instant AI tier (review_tier == 'ai'),
        # which the client chose and paid for precisely because it skips
        # review - it's delivered the moment the pipeline finishes, labelled
        # everywhere as AI-generated and not human-reviewed. A content-safety
        # flag still forces human review, so a flagged upload never
        # auto-delivers.
        is_instant_ai = (order["review_tier"] == "ai") and not order["content_safety_flagged"]
        final_status = "ready_for_delivery" if is_instant_ai else "awaiting_review"
        db.update_order_status(order_id, final_status)
        db.set_order_ai_cost(order_id, job.cost_usd)
        log.info("job finished", extra={"job_id": order_id, "user_id": order["client_id"],
                                         "final_status": final_status, "flagged_count": job.flagged_count,
                                         "ai_cost_usd": job.cost_usd})
        order = db.get_order(order_id)  # re-fetch: status/ai_cost above are now current
        _look_for_screen_text(order)
        if is_instant_ai:
            notify_client_order_ready(order)
            if ai_order_ready_hook:
                try:
                    ai_order_ready_hook(order)
                except Exception:  # noqa: BLE001 - webhook/video-render trouble must not fail a delivered order
                    log.warning("ai_order_ready_hook failed", extra={"job_id": order_id}, exc_info=True)
        else:
            notify_staff_needs_review(order)
    except Exception as exc:  # noqa: BLE001 - surface it to the client/staff UI
        if _order_gone(order_id, exc):
            return
        retry_count = db.increment_retry_count(order_id)
        if retry_count <= MAX_RETRIES:
            delay = RETRY_BACKOFF_S[min(retry_count - 1, len(RETRY_BACKOFF_S) - 1)]
            log.warning("job failed, retrying", extra={"job_id": order_id, "user_id": order["client_id"],
                        "attempt": retry_count, "max_retries": MAX_RETRIES,
                        "retry_in_s": delay, "error_message": str(exc)})
            # Same thread, same daemon job - no new infra to schedule a
            # delayed retry, just sleep-then-retry inline. Fine at this
            # scale (one job at a time); a real queue's scheduled-retry
            # feature is the thing to reach for once that's justified.
            time.sleep(delay)
            _run_job(order_id, is_retry=True)
            return
        log.error("job exhausted retries, dead-lettering", extra={
            "job_id": order_id, "user_id": order["client_id"],
            "attempts": retry_count, "error_message": str(exc),
        }, exc_info=True)
        db.update_order_status(order_id, "dead_letter", error=str(exc))
        notify_staff_dead_letter(db.get_order(order_id), str(exc))


def submit_job(order_id: str, resume: bool = False) -> None:
    """Fire-and-forget: kicks off processing on a daemon thread.

    resume: same real-money reason as _run_job's automatic retry path -
    staff manually hitting Retry on a stuck/dead-lettered order (the
    /staff/orders/{id}/retry route) is exactly the same situation as an
    automatic retry (a previous attempt's real ASR/MT work may already be
    sitting in the manifest), just human-triggered instead of exception-
    triggered. Default False because a genuinely NEW order (client just
    uploaded, first submit_job call ever for this id) has no prior
    manifest to resume from - True is only correct for a real re-attempt."""
    t = threading.Thread(target=_run_job, args=(order_id,), kwargs={"is_retry": resume}, daemon=True)
    t.start()
