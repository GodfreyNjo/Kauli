"""Our own copy of the video a YouTube order came from.

A dub is checked against the picture, and YouTube can refuse to show a video (the owner turned embedding off, a
region block, or YouTube is simply unreachable). So for an order that came from a YouTube link the system fetches the
video onto our own storage by itself, in the background, as soon as a dub is being prepared or opened in KeDApp. The
editor then plays our copy; the YouTube player stays available as a choice. A fetch that fails (YouTube also refuses
our server at times) is remembered for a few hours, so opening the editor does not retry on every click.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import kedapp_render

A = None
RETRY_AFTER_S = 6 * 3600
_LOCK = threading.Lock()
_RUNNING: dict[str, threading.Thread] = {}


def register(app_module) -> None:
    global A
    A = app_module


def _folder(order) -> Path:
    return Path(order["outdir"]) / "video_cache"


def _failed_marker(order) -> Path:
    return _folder(order) / ".copy_failed"


def state(order) -> str | None:
    """None (not from YouTube), "ready", "saving", "failed" (tried lately, could not) or "missing" (not tried yet)."""
    if not order["source_youtube_id"]:
        return None
    if kedapp_render.video_copy_path(order) is not None:
        return "ready"
    if order["id"] in _RUNNING:
        return "saving"
    marker = _failed_marker(order)
    if marker.exists() and time.time() - marker.stat().st_mtime < RETRY_AFTER_S:
        return "failed"
    return "missing"


def _fetch(order) -> None:
    try:
        A.fetch_youtube_video(order["source_youtube_id"], _folder(order))
        _failed_marker(order).unlink(missing_ok=True)
    except Exception:  # noqa: BLE001 - a fetch failing must never reach the editor; the YouTube player still works
        _folder(order).mkdir(parents=True, exist_ok=True)
        _failed_marker(order).write_text("could not fetch", encoding="utf-8")
    finally:
        with _LOCK:
            _RUNNING.pop(order["id"], None)


def ensure(order, background: bool = True) -> str | None:
    """Start fetching the copy if this is a YouTube order that has none and has not just failed. Returns its state."""
    if state(order) != "missing":
        return state(order)
    with _LOCK:
        if order["id"] in _RUNNING:
            return "saving"
        _RUNNING[order["id"]] = worker = threading.Thread(target=_fetch, args=(order,), daemon=True)
    worker.start()
    if not background:
        worker.join()
    return state(order)


def wait(order_id: str, timeout: float = 30.0) -> None:
    """Let a started fetch finish (used by tests)."""
    worker = _RUNNING.get(order_id)
    if worker is not None:
        worker.join(timeout)
