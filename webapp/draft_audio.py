"""Throwing away the draft audio of a dub once the customer has it and has not asked for changes.

While a dub is worked on, a lot of audio is made that the customer never receives: every earlier version of a
line, the audio kept for a provider the order was moved away from, the editor's helper tracks (the dub's voices and
the background on their own, the original's voices and the separated background, the waveform caches) and the undo
history. It is large, and only worth keeping while the customer might still ask for changes.

Forty-eight hours after the order was delivered, if the customer has said nothing since and the order is still
delivered (a revision would have moved it out of that state), all of that is removed. What is never touched: the
delivered files (the dub, its subtitles and videos), the recording the customer uploaded, and the audio of the lines
in the saved job (a later revision remakes the mix from those). If a revision does come after the clean-up, the
editor makes the helper tracks again the next time the job is opened.
"""
from __future__ import annotations

import contextlib
import shutil
import sys
import threading
import time
from pathlib import Path

from kauli.models import Job

from . import db, demos, quote_funnel

DISPOSE_AFTER_S = 48 * 3600
SWEEP_EVERY_S = 3600
DELIVERED = ("ready_for_delivery", "delivered")
MARKER = "draft_audio_removed.txt"
EDITOR_FILES = ("kedapp_voices.wav", "kedapp_bed.wav", "kedapp_vocals.wav", "kedapp_background.wav",
                "kedapp_source_8k.wav", "kedapp_separate_failed.txt", "kedapp_mix.json", "kedapp_mix_blocks.npy")
EDITOR_PATTERNS = ("kedapp_peaks_*.json", "kedapp_*.part.wav", "clone_*.wav", "kedapp_sample_*.wav")
A = None


def register(app_module) -> None:
    global A
    A = app_module
    if "pytest" not in sys.modules:
        threading.Thread(target=_sweep_forever, daemon=True).start()


def _asked_for_changes(conn, order) -> bool:
    """Whether the customer has written on this order since it was delivered."""
    row = conn.execute(
        "SELECT 1 FROM messages m JOIN users u ON u.id = m.sender_id WHERE m.order_id = ? AND u.role = 'client' "
        "AND m.created_at > ? LIMIT 1", (order["id"], order["status_changed_at"] or 0)).fetchone()
    return bool(row)


def _already_cleaned(order) -> bool:
    """Whether the clean-up was done since the order was last delivered (a new delivery starts it again)."""
    marker = Path(order["outdir"]) / MARKER
    return marker.exists() and marker.stat().st_mtime >= (order["status_changed_at"] or 0)


def due(now: float | None = None) -> list:
    """The dubs whose draft audio is due to go."""
    now = now or time.time()
    marks = ", ".join("?" * len(DELIVERED))
    conn = db.get_conn()
    try:
        rows = conn.execute(
            f"SELECT * FROM orders WHERE service_level = 'dub' AND status IN ({marks}) AND outdir IS NOT NULL "
            "AND outdir != '' AND status_changed_at IS NOT NULL AND status_changed_at <= ?",
            (*DELIVERED, now - DISPOSE_AFTER_S)).fetchall()
        return [o for o in rows if not _already_cleaned(o) and not _asked_for_changes(conn, o)]
    finally:
        conn.close()


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _drop(path: Path) -> int:
    """Remove a file or folder; returns the bytes freed."""
    if not path.exists():
        return 0
    freed = _size(path)
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)
    return freed


def dispose(order) -> int:
    """Remove this order's draft audio. Returns the bytes freed."""
    outdir = Path(order["outdir"])
    manifest = outdir / "manifest.json"
    freed = 0
    if not manifest.exists():                            # no job to read: only the editor's helper files remain
        return _finish(outdir, freed)
    job = Job.load(str(manifest))
    kept = {Path(s.audio_path).resolve() for s in job.segments if s.audio_path}
    segments = outdir / "segments"
    for file in segments.glob("*") if segments.is_dir() else []:
        if file.is_file() and file.resolve() not in kept:
            freed += _drop(file)
    if job.provider_audio:
        job.provider_audio = {}
        job.save(str(manifest))
    return _finish(outdir, freed)


def _finish(outdir: Path, freed: int) -> int:
    """Remove the editor's helper files and undo history, and note the clean-up is done. Returns the bytes freed."""
    for name in EDITOR_FILES:
        freed += _drop(outdir / name)
    for pattern in EDITOR_PATTERNS:
        for file in outdir.glob(pattern):
            freed += _drop(file)
    freed += _drop(outdir / "kedapp_history")
    stamp = time.strftime("%Y-%m-%d %H:%M")
    (outdir / MARKER).write_text(f"Draft audio removed {stamp} ({freed} bytes).\n", encoding="utf-8")
    return freed


def sweep_once(now: float | None = None) -> int:
    """Dispose of every due order's draft audio (and demos past their time). Returns how many orders were cleared."""
    demos.sweep(now)
    if A is not None:
        quote_funnel.follow_up(A.CONTACT_EMAIL, now)
    cleared = 0
    for order in due(now):
        try:
            freed = dispose(order)
        except (OSError, ValueError, KeyError, TypeError):
            continue                                     # one unreadable order must not stop the rest
        sender = A._system_sender_id() if A is not None else None
        if sender and freed:
            hours = DISPOSE_AFTER_S // 3600
            db.create_message(order["id"], sender, "internal",
                              f"Draft audio removed {hours} hours after delivery ({freed // 1024} KB freed).")
        cleared += 1
    return cleared


def _sweep_forever() -> None:
    time.sleep(300)                                      # let the app finish starting before the first look
    while True:
        with contextlib.suppress(Exception):             # a failed sweep must never take the app down; try again later
            sweep_once()
        time.sleep(SWEEP_EVERY_S)
