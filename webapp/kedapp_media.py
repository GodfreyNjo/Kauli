"""The pictures and sound KeDApp plays: the customer's video, the dub's mix and stems, and the waveforms
drawn on the timeline. Waveforms are worked out once per file version and kept beside the job, so a long
job does not pay for them twice.
"""
from __future__ import annotations

import json
import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from kauli import dub_mix
from kauli.mixer import extract_audio_window

from . import kedapp_api, kedapp_copy, kedapp_render

router = APIRouter(prefix="/staff/kedapp/{order_id}")
A = None
PEAK_RATE = 8000


def register(app_module) -> None:
    global A
    A = app_module
    kedapp_copy.register(app_module)
    app_module.app.include_router(router)


@router.get("/media/video")
def video(request: Request, order_id: str):
    _user, order = kedapp_api.open_job(request, order_id)
    path = Path(order["audio_path"] or "")
    if path.suffix.lower() not in (".mp4", ".mov", ".webm", ".m4v", ".mkv"):
        path = kedapp_render.video_copy_path(order) or path       # a YouTube order's audio-only file is no picture
    if not path.exists():
        raise HTTPException(404, "The original file is not on this server.")
    return FileResponse(str(path), media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")


@router.get("/media/{stem}")
def stem(request: Request, order_id: str, stem: str):
    _user, order = kedapp_api.open_job(request, order_id)
    path = kedapp_render.stem_paths(order).get(stem)
    if path is None or not path.exists():
        raise HTTPException(404, "That sound has not been made yet.")
    return FileResponse(str(path), media_type="audio/wav", headers={"Cache-Control": "no-cache"})


def _source_wav(order, total_ms: int) -> Path | None:
    """The original sound as a small mono wav the waveform can be read from (made once)."""
    path = Path(order["outdir"]) / "kedapp_source_8k.wav"
    if not path.exists() and not extract_audio_window(order["audio_path"], 0, total_ms, str(path), PEAK_RATE):
        return None
    return path


def _track_file(order, track: str, total_ms: int) -> Path | None:
    if track == "source":
        vocals = kedapp_render.stem_paths(order)["vocals"]
        return vocals if vocals.exists() else _source_wav(order, total_ms)
    return kedapp_render.stem_paths(order).get(track)


@router.get("/api/peaks")
def peaks(request: Request, order_id: str, track: str = "source", bps: int = 20):
    """Heights (0 to 1) for drawing a track's waveform, `bps` bars per second."""
    _user, order = kedapp_api.open_job(request, order_id)
    bps = max(5, min(bps, 50))
    job = kedapp_api._load(order)
    file = _track_file(order, track, job.source_duration_ms or 0)
    if file is None or not file.exists():
        return {"bps": bps, "peaks": []}
    cache = Path(order["outdir"]) / f"kedapp_peaks_{track}_{bps}_{int(file.stat().st_mtime)}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    data = {"bps": bps, "peaks": dub_mix.peaks_for_wav(str(file), bps)}
    for old in Path(order["outdir"]).glob(f"kedapp_peaks_{track}_{bps}_*.json"):
        old.unlink(missing_ok=True)
    cache.write_text(json.dumps(data), encoding="utf-8")
    return data
