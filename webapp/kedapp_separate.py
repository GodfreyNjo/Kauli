"""The voices and the background (music, applause, street noise) of a dubbing job's original, made apart.

A dub replaces the speaking voices, so the original voices have to go and whatever else was in the recording has to
stay. When a dubbing job is opened, the system separates its original recording into those two by itself, in the
background of the server (see kauli/providers/separate.py for how). The editor then has three sounds it can play on
their own: the original voices, the background, and the dub's voices. The background also goes under the dub, so
the music carries on beneath it; where a stretch of the original is kept as it is, the original replaces the
background for that stretch.

It is slow (about as long as the recording itself) and uses the processor, so one job is separated at a time. A failure
is remembered for a few hours so that opening the editor does not retry at once.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from kauli.providers import separate

from . import kedapp_render

RETRY_AFTER_S = 6 * 3600
_LOCK = threading.Lock()
_ONE_AT_A_TIME = threading.Semaphore(1)
_RUNNING: dict[str, threading.Thread] = {}
on_done = None        # set by kedapp_api: remake the mixed dub once the background is known


def _marker(order) -> Path:
    return Path(order["outdir"]) / "kedapp_separate_failed.txt"


def state(order) -> str:
    """"ready", "working", "failed", "off" (switched off on this server) or "missing" (not started yet)."""
    paths = kedapp_render.stem_paths(order)
    if paths["vocals"].exists() and paths["background"].exists():
        return "ready"
    if order["id"] in _RUNNING:
        return "working"
    if not separate.enabled():
        return "off"
    marker = _marker(order)
    if marker.exists() and time.time() - marker.stat().st_mtime < RETRY_AFTER_S:
        return "failed"
    return "missing"


def note(order) -> str:
    """Why it failed, in words an editor can read (empty when it did not)."""
    marker = _marker(order)
    return marker.read_text(encoding="utf-8").strip() if marker.exists() and state(order) == "failed" else ""


def _work(order) -> None:
    paths = kedapp_render.stem_paths(order)
    parts = {name: paths[name].with_suffix(".part.wav") for name in ("vocals", "background")}
    try:
        with _ONE_AT_A_TIME:
            separate.split(order["audio_path"], str(parts["vocals"]), str(parts["background"]))
        for name, part in parts.items():
            os.replace(part, paths[name])                 # a half-written file never looks finished
        _marker(order).unlink(missing_ok=True)
        if on_done:
            on_done(order)
    except separate.SeparationError as exc:
        _marker(order).write_text(str(exc), encoding="utf-8")
    except Exception:  # noqa: BLE001 - the editor works from the original sound whatever happens here
        _marker(order).write_text("Voice and music could not be separated.", encoding="utf-8")
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)
        with _LOCK:
            _RUNNING.pop(order["id"], None)


def ensure(order) -> str:
    """Start separating this job's original if it can be and has not been done or tried lately. Returns the state."""
    if state(order) != "missing" or not order["audio_path"]:
        return state(order)
    with _LOCK:
        if order["id"] in _RUNNING:
            return "working"
        _RUNNING[order["id"]] = worker = threading.Thread(target=_work, args=(order,), daemon=True)
    worker.start()
    return "working"


def wait(order_id: str, timeout: float = 60.0) -> None:
    """Let a started separation finish (used by tests)."""
    worker = _RUNNING.get(order_id)
    if worker is not None:
        worker.join(timeout)
