"""The delivery pack of a dub: the files a production company asks for, in one download.

The final mix, the dubbed voices and the background on their own, subtitles in both languages and the dubbing script.
"""
from __future__ import annotations

import csv
import io
import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from starlette.background import BackgroundTask

from kauli.subtitles import to_srt, to_vtt

from . import kedapp_render

router = APIRouter()
A = None


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _clock(ms: int) -> str:
    seconds, ms = divmod(int(ms), 1000)
    return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}.{ms:03d}"


def script_csv(job) -> str:
    """One row per line: when it is said, who says it, the original and the dubbed words."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["start", "end", "speaker", "original", "dubbed"])
    for seg in job.segments:
        if seg.segment_type == "gap":
            continue
        who = job.speaker_display_names.get(seg.speaker_id or "", seg.speaker_id or "")
        row = [_clock(seg.slot_start_ms), _clock(seg.slot_end_ms), who, seg.source_final_text, seg.final_text]
        writer.writerow([f"'{c}" if c.startswith(("=", "+", "-", "@")) else c for c in row])   # never a formula
    return out.getvalue()


def build(order, job, target: str) -> list[str]:
    """Write the pack to `target`; returns the names put in it."""
    stems = kedapp_render.stem_paths(order)
    names = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as pack:
        for name, path in ((f"mix_{order['target_lang']}.wav", stems["mix"]),
                           ("dubbed_voices.wav", stems["voices"]), ("background.wav", stems["bed"])):
            if Path(path).exists():
                pack.write(path, name)
                names.append(name)
        texts = {f"subtitles_{order['target_lang']}.srt": to_srt(job),
                 f"subtitles_{order['target_lang']}.vtt": to_vtt(job),
                 f"transcript_{order['source_lang']}.srt": to_srt(job, source=True),
                 "dubbing_script.csv": script_csv(job)}
        for name, text in texts.items():
            pack.writestr(name, text)
            names.append(name)
    return names


@router.get("/staff/orders/{order_id}/delivery-pack.zip")
def download(request: Request, order_id: str):
    user = A.current_user(request)
    if not user or user["role"] != "staff":
        return RedirectResponse("/login", status_code=303)
    order = A.db.get_order(order_id)
    job = A._load_job(order) if order else None
    if job is None:
        return HTMLResponse("This job is not ready yet.", status_code=404)
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)    # noqa: SIM115 - removed after it is sent
    handle.close()
    build(order, job, handle.name)
    return FileResponse(handle.name, media_type="application/zip", filename=f"kauli_{order_id}_delivery.zip",
                        background=BackgroundTask(Path(handle.name).unlink, missing_ok=True))
