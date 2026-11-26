"""Undo and redo for KeDApp: the training says undo works for any action, including waveform changes, splits and merges.

Before every change the job's manifest is copied aside; undo puts the latest copy back (and keeps the current one for
redo). Because KeDApp never overwrites an audio file (see kedapp_render), a restored manifest always finds its audio.
The editor is told what was undone, as the training shows ("a notification describes what was just undone").
"""
from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path

MAX_STEPS = 60
_locks: dict[str, threading.RLock] = {}
_guard = threading.Lock()


def lock_for(order_id: str) -> threading.RLock:
    """One lock per order: edits to a job happen one at a time, so two quick changes never overwrite each other."""
    with _guard:
        return _locks.setdefault(order_id, threading.RLock())


def _dir(outdir: str) -> Path:
    path = Path(outdir) / "kedapp_history"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read(outdir: str) -> dict:
    index = _dir(outdir) / "index.json"
    if index.exists():
        return json.loads(index.read_text(encoding="utf-8"))
    return {"undo": [], "redo": [], "n": 0}


def _write(outdir: str, state: dict) -> None:
    (_dir(outdir) / "index.json").write_text(json.dumps(state), encoding="utf-8")


def _copy_in(outdir: str, state: dict) -> str:
    state["n"] += 1
    name = f"{state['n']:05d}.json"
    shutil.copyfile(Path(outdir) / "manifest.json", _dir(outdir) / name)
    return name


def checkpoint(outdir: str, label: str) -> None:
    """Remember the job as it is now, before a change described by `label`. A new change ends any redo."""
    state = _read(outdir)
    for entry in state["redo"]:
        (_dir(outdir) / entry["file"]).unlink(missing_ok=True)
    state["redo"] = []
    state["undo"].append({"file": _copy_in(outdir, state), "label": label})
    for old in state["undo"][:-MAX_STEPS]:
        (_dir(outdir) / old["file"]).unlink(missing_ok=True)
    state["undo"] = state["undo"][-MAX_STEPS:]
    _write(outdir, state)


def _swap(outdir: str, take: str, give: str) -> str | None:
    state = _read(outdir)
    if not state[take]:
        return None
    entry = state[take].pop()
    state[give].append({"file": _copy_in(outdir, state), "label": entry["label"]})
    shutil.copyfile(_dir(outdir) / entry["file"], Path(outdir) / "manifest.json")
    (_dir(outdir) / entry["file"]).unlink(missing_ok=True)
    _write(outdir, state)
    return entry["label"]


def undo(outdir: str) -> str | None:
    """Put the job back as it was before the last change. Returns what was undone, or None."""
    return _swap(outdir, "undo", "redo")


def redo(outdir: str) -> str | None:
    return _swap(outdir, "redo", "undo")


def status(outdir: str) -> dict:
    state = _read(outdir)
    return {"can_undo": bool(state["undo"]), "undo_label": state["undo"][-1]["label"] if state["undo"] else "",
            "can_redo": bool(state["redo"]), "redo_label": state["redo"][-1]["label"] if state["redo"] else ""}
