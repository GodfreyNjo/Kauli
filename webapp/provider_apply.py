"""Pointing one order at another dubbing provider and making its voices again, by itself.

On an order's page the model switch used to set the provider for the next orders only. Staff are now asked whether a
new choice is for this order or for the next ones. For this order, the voices are made again with the chosen provider
straight away (every line, in the background, because a long dub takes minutes), so nobody has to find the lines and
redo them by hand. The order keeps its own provider afterwards, as any later edit or redo carries on with it.
"""
from __future__ import annotations

import threading

from kauli import dub_ops, provider_audio

from . import db, kedapp_history, kedapp_jobs, kedapp_render, kedapp_voices, provider_health

A = None
_LOCK = threading.Lock()
_RUNNING: dict[str, threading.Thread] = {}


def register(app_module) -> None:
    global A
    A = app_module
    app_module.templates.env.globals["voice_clone_status"] = clone_status


def busy(order_id: str) -> bool:
    return order_id in _RUNNING


def clone_status(order_id: str) -> dict:
    """Whether speakers may be cloned if this order moves to ElevenLabs; if not, why (shown in the question)."""
    order = db.get_order(order_id)
    if not order or not order["voice_clone_consent_given_at"]:
        return {"ok": False, "why": "Cloning needs the customer's consent for voice cloning, which this order lacks."}
    if not A._elevenlabs_configured():
        return {"ok": False, "why": "ElevenLabs is not switched on for this server."}
    return {"ok": True, "why": ""}


def _voices_for_elevenlabs(order, job, clone: bool) -> list[str]:
    """Each speaker's voice before the lines are spoken: a clone of their own where asked for and possible, otherwise
    the ready-made voice that fits them best. Returns what was done, for the order's notes."""
    notes = kedapp_voices.clone_all(order, job, kedapp_jobs.level_for(order)) if clone else []
    if clone:
        notes.insert(0, "Cloned each speaker's voice where there was enough clear speech.")
    return notes + kedapp_voices.assign_best_voices(order, job)


def _remake_in_kedapp(order, job, provider: str = "", clone: bool = False, previous: str = "") -> list[str]:
    """A dub checked in KeDApp. The audio of the provider the order is leaving is kept; the new provider's earlier
    audio is taken back for every line that has not changed; every other line is spoken again, and the mix is remade."""
    with kedapp_history.lock_for(order["id"]):
        if previous and previous != provider:
            provider_audio.keep(job, previous, kedapp_render.audio_fingerprint)
        provider_audio.restore_voices(job, provider)
        notes = _voices_for_elevenlabs(order, job, clone) if provider == "elevenlabs" else []
        speech = [s for s in job.segments if s.segment_type != "gap" and not s.retain_original]
        for seg in speech:
            dub_ops.mark_stale(seg)
        reused = provider_audio.restore_lines(job, provider, kedapp_render.audio_fingerprint)
        if reused:
            notes.insert(0, f"Reused {reused} of {len(speech)} lines from the earlier audio; made the rest again.")
        kedapp_render.resynthesize_stale(order, job, kedapp_jobs.level_for(order))
        kedapp_history.checkpoint(order["outdir"], "Voices remade with another provider")
        job.save(str(A.Path(order["outdir"]) / "manifest.json"))
        kedapp_render.rebuild_mix(order, job)
    return notes


def _remake_whole(order, job) -> None:
    """Any other dub: the editor's whole-file redo, with the order's (new) voice provider."""
    name, voice_id = A._current_tts_route(order)
    provider = A.get_tts(name)
    for seg in job.segments:
        A._render_segment_audio(order, job, seg, provider, voice_id)
    total = job.source_duration_ms or (job.segments[-1].end_ms if job.segments else 0)
    pieces = [(s.start_ms, s.audio_path) for s in job.segments]
    track = A.build_timeline(pieces, total, sample_rate=provider.sample_rate)
    A.write_wav_mono(str(A.Path(order["outdir"]) / f"dub_{order['target_lang']}.wav"), track, provider.sample_rate)
    job.save(str(A.Path(order["outdir"]) / "manifest.json"))


def _work(order_id: str, label: str, user_id: str, provider: str = "", clone: bool = False, previous: str = "") -> None:
    try:
        order = db.get_order(order_id)
        job = A._load_job(order)
        if job is None:
            note = f"Voices will be made with {label} when the job has been processed."
        elif kedapp_jobs.is_dub(order):
            notes = _remake_in_kedapp(order, job, provider, clone, previous)
            note = " ".join([f"The voice lines are ready with {label}."] + notes)
        else:
            _remake_whole(order, job)
            note = f"Every voice line was made again with {label}."
    except Exception as exc:  # noqa: BLE001 - the staff member is told what went wrong in the order's notes
        note = f"The voices could not be made again with {label}: {str(exc)[:200]}"
    finally:
        with _LOCK:
            _RUNNING.pop(order_id, None)
    db.create_message(order_id, user_id, "internal", note)


def start_revoice(order, user, provider: str, clone: bool = False) -> None:
    """Move the order to `provider` for its voices and make every voice line again in the background. With ElevenLabs
    each speaker gets a voice that fits them, or a clone of their own where `clone` is asked for and allowed."""
    label = provider_health.NAMES.get(provider, provider)
    previous = order["tts"]
    db.set_order_provider(order["id"], "tts", provider)
    db.create_message(order["id"], user["id"], "internal",
                      f"Dubbing voices switched to {label}. Preparing the voice lines now; earlier audio is reused.")
    with _LOCK:
        if order["id"] in _RUNNING:
            return
        args = (order["id"], label, user["id"], provider, clone, previous)
        worker = threading.Thread(target=_work, args=args, daemon=True)
        _RUNNING[order["id"]] = worker
    worker.start()


def wait(order_id: str, timeout: float = 60.0) -> None:
    """Let a started remake finish (used by tests)."""
    worker = _RUNNING.get(order_id)
    if worker is not None:
        worker.join(timeout)
