"""Blog cover pictures at the size a page shows them.

Covers are uploaded as large PNGs (about 2 MB each). A page asks for a width (`?w=640` on a list card, `?w=1200` in a
post) and gets a WebP of that width, made once and kept next to the original. Social previews ask for a JPEG, which
every service reads.
"""
from __future__ import annotations

from pathlib import Path

from fastapi.responses import FileResponse

WIDTHS = (480, 640, 960, 1200)
CACHE = "public, max-age=604800"


def _target(original: Path, width: int, kind: str) -> Path:
    stamp = int(original.stat().st_mtime)
    return original.with_name(f"{original.stem}.w{width}.{stamp}.{kind}")


def _make(original: Path, target: Path, width: int, kind: str) -> None:
    from PIL import Image

    with Image.open(original) as image:
        image = image.convert("RGB")
        if image.width > width:
            image = image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)
        temporary = target.with_suffix(".part")
        if kind == "webp":
            image.save(temporary, "WEBP", quality=80, method=5)
        else:
            image.save(temporary, "JPEG", quality=82, optimize=True, progressive=True)
        temporary.replace(target)                       # never serve a half-written file


def response(path: str, width: int = 0, kind: str = "webp"):
    """The cover at `width` (one of WIDTHS) in `kind` (webp or jpg); the original when no width is asked for."""
    original = Path(path)
    if width not in WIDTHS:
        return FileResponse(original, headers={"Cache-Control": CACHE})
    kind = "jpg" if kind == "jpg" else "webp"
    target = _target(original, width, kind)
    if not target.exists():
        try:
            _make(original, target, width, kind)
        except (OSError, ValueError):
            return FileResponse(original, headers={"Cache-Control": CACHE})        # still shown when it cannot shrink
    media = "image/webp" if kind == "webp" else "image/jpeg"
    return FileResponse(target, media_type=media, headers={"Cache-Control": CACHE})
