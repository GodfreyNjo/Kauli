"""The pictures and sound KeDApp plays: the customer's video, the dub's mix and stems, and the waveforms
drawn on the timeline. Waveforms are worked out once per file version and kept beside the job, so a long
job does not pay for them twice.
"""
from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from kauli.mixer import extract_audio_window

from . import kedapp_api, kedapp_copy, kedapp_mixcache, kedapp_render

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
def peaks(request: Request, order_id: str, track: str = "source", bps: int = 20, from_ms: int | None = None,
          to_ms: int | None = None):
    """Heights (0 to 1) for drawing a track's waveform, `bps` bars per second. With from_ms and to_ms, only that
    stretch (after an edit remade it): `start` is the first bar's index and `top` the scale, which the page checks."""
    _user, order = kedapp_api.open_job(request, order_id)
    bps = max(5, min(bps, 50))
    total = (kedapp_api._load(order).source_duration_ms or 0) if track == "source" else 0
    file = _track_file(order, track, total)
    if file is None or not file.exists():
        return {"bps": bps, "peaks": [], "start": 0, "top": 1.0}
    data = kedapp_mixcache.load_peaks(Path(order["outdir"]), track, file, bps)
    raw, top = data["raw"], data["top"]
    start = max(0, int((from_ms or 0) / 1000 * bps))
    stop = len(raw) if to_ms is None else min(len(raw), -(-int(to_ms) * bps // 1000))
    return {"bps": bps, "start": start, "top": top, "peaks": [round(v / top, 3) for v in raw[start:stop]]}
