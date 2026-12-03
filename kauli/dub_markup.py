"""The small markup a dubbing editor types into a translated line to steer the voice.

    <pause />            a pause a little longer than a full stop
    <break time />       a slightly shorter pause
    <break time="0.8s" />   a pause of exactly that long ("800ms" works too)
    {p:0.5}              a pause of half a second
    {v:Mesa Verde|may-sa vair-dey}   shown as "Mesa Verde" in the text and subtitles, spoken as "may-sa vair-dey"
    {e:urgently}         how the line should be delivered (Premium jobs only; see EMOTION_SUPPORT)

The tags are an editing aid and never reach a customer: `written_text` gives the clean line for captions and
display, `plan` turns a line into what the voice reads and where it pauses. Pure functions, no I/O, so the editor,
the renderer and the tests all agree on what a tag means.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .directions import without_notes

PAUSE_MS = 600
SHORT_BREAK_MS = 300
MAX_PAUSE_MS = 5000
# Which voices can act an emotion. Others read the line plainly and the editor is told, so nobody is promised a
# performance the voice cannot give. ElevenLabs acts it as an inline audio tag ("[softly]"); the renderer makes sure a
# model that understands those tags is used, because an older one would read the tag aloud.
EMOTION_SUPPORT = {"elevenlabs": "audio-tags"}


def supports_emotion(provider: str) -> bool:
    return provider in EMOTION_SUPPORT

_TAG = re.compile(
    r"\{(?P<kind>[vep]):(?P<body>[^{}]*)\}"
    r"|<(?P<xml>pause|break)\b(?P<attrs>[^<>]*?)/?>")
_TIME = re.compile(r'time\s*=\s*"?(?P<n>\d+(?:\.\d+)?)\s*(?P<unit>ms|s)?"?', re.I)
_SPACES = re.compile(r"[ \t]+")


@dataclass
class Plan:
    """What a voice should do with one line: read each chunk, then pause for the given time."""
    chunks: list[tuple[str, int]] = field(default_factory=list)
    emotions: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _pause_ms(match: re.Match) -> int | None:
    """The length of a pause tag in milliseconds, or None when the tag is not a valid pause."""
    if match.group("xml") == "pause":
        return PAUSE_MS
    if match.group("xml") == "break":
        timed = _TIME.search(match.group("attrs") or "")
        if timed is None:
            return SHORT_BREAK_MS
        ms = float(timed.group("n")) * (1 if (timed.group("unit") or "s").lower() == "ms" else 1000)
        return int(min(ms, MAX_PAUSE_MS))
    if match.group("kind") == "p":
        try:
            return int(min(float(match.group("body")) * 1000, MAX_PAUSE_MS))
        except ValueError:
            return None
    return None


def _clean(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def written_text(text: str) -> str:
    """The line as a viewer reads it: pronunciation tags show their written form, pauses and emotions vanish."""
    def show(m: re.Match) -> str:
        if m.group("kind") == "v":
            return m.group("body").split("|", 1)[0]
        return ""
    return without_notes(_clean(_TAG.sub(show, text or "")))


def spoken_text(text: str) -> str:
    """The line as the voice says it, pauses and emotions removed (used to measure how long it will take)."""
    def say(m: re.Match) -> str:
        if m.group("kind") == "v":
            body = m.group("body")
            return body.split("|", 1)[1] if "|" in body else body
        return ""
    return _clean(_TAG.sub(say, text or ""))


def plan(text: str, provider: str = "", emotions_allowed: bool = True) -> Plan:
    """Split a line into the chunks a voice reads and the pauses between them."""
    out = Plan()
    pending, last = "", 0
    for m in _TAG.finditer(text or ""):
        pending += text[last:m.start()]
        last = m.end()
        if m.group("kind") == "v":
            body = m.group("body")
            pending += body.split("|", 1)[1] if "|" in body else body
        elif m.group("kind") == "e":
            pending += _take_emotion(out, m.group("body").strip(), provider, emotions_allowed)
        else:
            ms = _pause_ms(m)
            if ms is None:
                out.problems.append(f"The pause {m.group(0)} is not a number of seconds.")
                continue
            if _clean(pending):
                out.chunks.append((_clean(pending), ms))
                pending = ""
            elif out.chunks:
                text_part, before = out.chunks[-1]
                out.chunks[-1] = (text_part, before + ms)
    pending += (text or "")[last:]
    if _clean(pending):
        out.chunks.append((_clean(pending), 0))
    return out


def _take_emotion(out: Plan, emotion: str, provider: str, allowed: bool) -> str:
    """What an emotion tag becomes in the spoken text: an inline audio tag for a voice that can act it, else nothing."""
    if not emotion:
        out.problems.append("An emotion tag is empty: write {e:soft} or {e:urgently}.")
    elif not allowed:
        out.problems.append(f"{{e:{emotion}}} is only for Premium jobs, so it was ignored.")
    elif not supports_emotion(provider):
        out.problems.append(f"This voice cannot act {{e:{emotion}}}; the line is read plainly.")
    else:
        out.emotions.append(emotion)
        return f" [{emotion}] "
    return ""


def validate(text: str) -> list[str]:
    """Mistakes in the markup an editor should fix before resynthesizing."""
    problems = []
    stripped = _TAG.sub("", text or "")
    if "{" in stripped or "}" in stripped:
        problems.append("A { or } is not part of a complete tag such as {v:ADA|A-D-A}.")
    for m in _TAG.finditer(text or ""):
        if m.group("kind") == "v":
            written, _, spoken = m.group("body").partition("|")
            if not written.strip() or not spoken.strip():
                problems.append(f"{m.group(0)} needs both parts: {{v:written|spoken}}.")
        elif m.group("kind") == "p" and _pause_ms(m) is None:
            problems.append(f"{m.group(0)} needs a number of seconds, for example {{p:0.5}}.")
    return problems


def insert_tag(text: str, tag: str, at: int) -> str:
    """Put a tag into a line at a character position, keeping one space either side."""
    at = max(0, min(at, len(text)))
    before, after = text[:at].rstrip(), text[at:].lstrip()
    return _clean(f"{before} {tag} {after}")
