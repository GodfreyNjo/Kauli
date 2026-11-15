"""The captioned video for a look chosen with a size and a colour (see kauli/caption_formats.py): which caption file to
write and what size the finished video is, so the render in app.py stays a short list of steps."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from kauli import caption_formats, word_sync


def write_ass(job, variant: str, ass_path: Path, src_size: tuple[int, int], source: bool,
              media: Path | None = None) -> tuple[int, int] | None:
    """Writes the caption file for this look, laid out for the size of the video. Returns that size when the picture
    is re-framed for a social site, or None when the video keeps its own size."""
    look, fmt, color = caption_formats.parse_variant(variant)
    if media:
        attach_voiced(job, media, ass_path.parent)             # the words follow where the speech really is
    width, height = caption_formats.output_size(fmt, *src_size)
    if fmt != "original":
        job.top_ranges = None            # the picture is re-framed, so the video's own text is no longer where it was
    ass_path.write_text(caption_formats.to_ass(job, look, source=source, width=width, height=height, color=color),
                        encoding="utf-8")
    return None if fmt == "original" else (width, height)


# Where a finished video can be posted from: the site's own upload page, opened once the video is saved. (Posting
# straight from Kauli needs each platform's own approval of the app, so it is not done here.)
SHARE_SITES = {
    "youtube": ("YouTube", "https://www.youtube.com/upload"),
    "tiktok": ("TikTok", "https://www.tiktok.com/creator-center/upload"),
    "instagram": ("Instagram", "https://www.instagram.com/"),
    "facebook": ("Facebook", "https://www.facebook.com/reels/create"),
    "x": ("X", "https://x.com/compose/post"),
    "linkedin": ("LinkedIn", "https://www.linkedin.com/feed/"),
}


def register(app_module) -> None:
    """Makes the colours, sizes and sites available to the order page's templates."""
    env = app_module.templates.env
    env.globals["caption_colors"] = caption_formats.COLORS
    env.globals["caption_sizes"] = caption_formats.FORMATS
    env.globals["caption_share_sites"] = SHARE_SITES


# ---- word timing from the speech itself (kauli/word_sync.py), for recordings nobody has timed word by word
VOICED_FILE = "voiced.json"
_PENDING_FILE = "voiced.pending"
_PENDING_STALE_SECONDS = 30 * 60


def attach_voiced(job, media: Path, outdir: Path) -> None:
    """Gives each segment that has no recognizer word times the stretches where the recording has speech (found once and
    kept beside the order), so its words are timed to the speech. Quietly does nothing when the audio cannot be read."""
    try:
        voiced = word_sync.voiced_intervals(Path(media), Path(outdir) / VOICED_FILE)
    except Exception:  # noqa: BLE001 - without it the words are spread over the caption, as before
        return
    for seg in job.segments:
        if not getattr(seg, "words", None):
            seg.voiced = voiced


def _find_in_background(media: Path, outdir: Path) -> None:
    marker = Path(outdir) / _PENDING_FILE
    try:
        word_sync.voiced_intervals(media, Path(outdir) / VOICED_FILE)
    except Exception:  # noqa: BLE001 - tried again the next time the order is opened
        pass
    finally:
        marker.unlink(missing_ok=True)


def attach_cached(job, order) -> None:
    """Used wherever an order's captions are shown: uses the speech stretches when they have been found, and for a
    hand-typed recording starts finding them in the background (once), so the preview matches the burned-in video."""
    outdir, media = Path(order["outdir"]), Path(order["audio_path"] or "")
    if not job or order["asr"] != "manual" or not media.is_file():
        return
    if (outdir / VOICED_FILE).exists():
        attach_voiced(job, media, outdir)
        return
    marker = outdir / _PENDING_FILE
    if marker.exists() and time.time() - marker.stat().st_mtime < _PENDING_STALE_SECONDS:
        return
    try:
        marker.write_text("1", encoding="utf-8")
        threading.Thread(target=_find_in_background, args=(media, outdir), daemon=True, name="voiced").start()
    except OSError:
        pass
