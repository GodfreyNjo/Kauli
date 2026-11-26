"""Pointing one order at another dubbing provider and making its voices again, by itself.

On an order's page the model switch used to set the provider for the next orders only. Staff are now asked whether a
new choice is for this order or for the next ones. For this order, the voices are made again with the chosen provider
straight away (every line, in the background, because a long dub takes minutes), so nobody has to find the lines and
redo them by hand. The order keeps its own provider afterwards, as any later edit or redo carries on with it.
"""
from __future__ import annotations

import threading

from kauli import dub_ops

from . import db, kedapp_history, kedapp_jobs, kedapp_render, provider_health

A = None
_LOCK = threading.Lock()
_RUNNING: dict[str, threading.Thread] = {}


def register(app_module) -> None:
    global A
    A = app_module


def busy(order_id: str) -> bool:
    return order_id in _RUNNING


def _remake_in_kedapp(order, job) -> None:
    """A dub checked in KeDApp: every dubbed line is marked out of date and spoken again, then the mix is remade."""
    with kedapp_history.lock_for(order["id"]):
        for seg in job.segments:
            if seg.segment_type != "gap" and not seg.retain_original:
                dub_ops.mark_stale(seg)
        kedapp_render.resynthesize_stale(order, job, kedapp_jobs.level_for(order))
        kedapp_history.checkpoint(order["outdir"], "Voices remade with another provider")
        job.save(str(A.Path(order["outdir"]) / "manifest.json"))
        kedapp_render.rebuild_mix(order, job)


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


def _work(order_id: str, label: str, user_id: str) -> None:
    try:
        order = db.get_order(order_id)
        job = A._load_job(order)
        if job is None:
            note = f"Voices will be made with {label} when the job has been processed."
        else:
            (_remake_in_kedapp if kedapp_jobs.is_dub(order) else _remake_whole)(order, job)
            note = f"Every voice line was made again with {label}."
    except Exception as exc:  # noqa: BLE001 - the staff member is told what went wrong in the order's notes
        note = f"The voices could not be made again with {label}: {str(exc)[:200]}"
    finally:
        with _LOCK:
            _RUNNING.pop(order_id, None)
    db.create_message(order_id, user_id, "internal", note)


def start_revoice(order, user, provider: str) -> None:
    """Move the order to `provider` for its voices and make every voice line again in the background."""
    label = provider_health.NAMES.get(provider, provider)
    db.set_order_provider(order["id"], "tts", provider)
    db.create_message(order["id"], user["id"], "internal",
                      f"Dubbing voices switched to {label}. Making every voice line again with it now.")
    with _LOCK:
        if order["id"] in _RUNNING:
            return
        worker = threading.Thread(target=_work, args=(order["id"], label, user["id"]), daemon=True)
        _RUNNING[order["id"]] = worker
    worker.start()


def wait(order_id: str, timeout: float = 60.0) -> None:
    """Let a started remake finish (used by tests)."""
    worker = _RUNNING.get(order_id)
    if worker is not None:
        worker.join(timeout)
