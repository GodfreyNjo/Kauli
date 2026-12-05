"""Transcripts on public pages: one shape for every page that shows one (podcast episodes, demo videos).

A transcript is a list of lines {t, stamp, who, text}. `t` is the start in seconds when the line had a timestamp
("[00:01:23] Speaker 1: ..." is how Kauli writes them), so the page can jump the player there and follow along.
The text is always in the page itself (collapsed, not loaded later), so search engines read it.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

LINE = re.compile(r"^\s*\[?((?:\d{1,2}:)?\d{1,2}:\d{2})\]?\s*(.*)$")
WHO = re.compile(r"^([A-Z][\w .'-]{0,40}?):\s+(.+)$")
STATIC = Path(__file__).parent / "static"


def _seconds(stamp: str) -> int:
    total = 0
    for part in stamp.split(":"):
        total = total * 60 + int(part)
    return total


def lines_from_text(text: str) -> list[dict]:
    """Kauli's text transcript (one paragraph per line, optional [time] and Speaker:) as transcript lines."""
    out = []
    for raw in re.split(r"\n\s*\n|\n", text or ""):
        raw = raw.strip()
        if not raw:
            continue
        stamp, rest = "", raw
        timed = LINE.match(raw)
        if timed and timed.group(2):
            stamp, rest = timed.group(1), timed.group(2)
        named = WHO.match(rest)
        who, words = (named.group(1), named.group(2)) if named else ("", rest)
        out.append({"t": _seconds(stamp) if stamp else None, "stamp": stamp, "who": who, "text": words})
    return out


def plain(lines: list[dict], limit: int = 5000) -> str:
    """The transcript as one string for structured data."""
    text = " ".join((f"{line['who']}: " if line["who"] else "") + line["text"] for line in lines)
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def demo_video(base: str, scenario: dict, lang: str, name: str, speaker: str = "") -> dict:
    """A demo video's transcript lines and its VideoObject data (lang "en" is the original script)."""
    text = scenario["en"] if lang == "en" else scenario["tr"].get(lang, "")
    lines = [{"t": None, "stamp": "", "who": speaker, "text": s, "lang": lang} for s in _sentences(text)]
    file = STATIC / "demo" / f"{name}.mp4"
    stamp = file.stat().st_mtime if file.exists() else 0
    made = datetime.fromtimestamp(stamp, tz=timezone.utc).isoformat(timespec="seconds")      # Google wants a timezone
    data = {"@context": "https://schema.org", "@type": "VideoObject", "name": scenario.get("headline", "Kauli demo"),
            "description": scenario.get("label", "") + ": " + scenario.get("headline", ""), "inLanguage": lang,
            "thumbnailUrl": f"{base}/static/demo/{name}.jpg", "contentUrl": f"{base}/static/demo/{name}.mp4",
            "uploadDate": made, "transcript": plain(lines)}
    return {"lines": lines, "jsonld": data}
