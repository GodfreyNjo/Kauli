"""The captioned video for a look chosen with a size and a colour (see kauli/caption_formats.py): which caption file to
write and what size the finished video is, so the render in app.py stays a short list of steps."""
from __future__ import annotations

from pathlib import Path

from kauli import caption_formats


def write_ass(job, variant: str, ass_path: Path, src_size: tuple[int, int], source: bool) -> tuple[int, int] | None:
    """Writes the caption file for this look, laid out for the size of the video. Returns that size when the picture
    is re-framed for a social site, or None when the video keeps its own size."""
    look, fmt, color = caption_formats.parse_variant(variant)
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
