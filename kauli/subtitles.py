"""SRT / WebVTT writers. Deliverable formats, not an afterthought -
half your early clients will want the subtitle file more than the audio.

How a caption is laid out is one set of rules, applied to every file we deliver (SRT, VTT, the captions burned into a
video and the live captions in the order preview):

* at most 2 lines on screen at a time (one line on request);
* each line at most 42 characters, spaces included (20 for Chinese, Japanese and Korean, which have no spaces), or 32
  (16) on request;
* a caption starts when its first word is spoken and ends when its last word is, from the recogniser's word times,
  and is split where the speaker pauses for 1.5 seconds or more;
* a reading speed of about 20 characters a second, never asked to go past 30: a caption that would be read too fast
  stays up a little longer, but only into silence, never over the next caption;
* an editor decides when a caption drops. A caption that ends a sentence (a full stop, question mark or exclamation mark) or
  is followed by a paragraph break is closed: it goes when its speech does, once it has had time to be read. A caption the
  editor has not closed (no sentence end, no paragraph break: a sound tag such as [MUSIC PLAYING], or the last words of the
  dialogue) stays for its full 6 seconds, or until the next caption starts. No caption is ever on screen for more than 6
  seconds, and none outlives the media, so a trailing 30 seconds of silence is never covered by stale text;
* a long sentence is split into several captions that follow the speech, not squeezed into one;
* a sound tag in [square brackets] is a caption of its own: the only thing on screen while it shows, until the
  speech comes back or another sound starts, or for 6 seconds at most;
* no word is ever dropped: only the layout changes, never the text.
"""
from __future__ import annotations

import math
import re

from . import word_sync
from .models import Job
from .screen_text import is_top

MAX_CAPTION_DISPLAY_MS = 6000
MAX_LINES = 2
MAX_LINE_CHARS = 42
MAX_LINE_CHARS_CJK = 20
SHORT_LINE_CHARS = 32     # a shorter line on request, as for phones and vertical video
SHORT_LINE_CHARS_CJK = 16
Shape = tuple[int, int]   # a caption layout: (lines on screen, characters a line)
STANDARD: Shape = (MAX_LINES, MAX_LINE_CHARS)
MIN_CAPTION_MS = 1000
READING_CPS = 20          # the comfortable speed we aim for
MAX_CPS = 30              # the most we ever ask a viewer to read
CUE_GAP_MS = 40           # a clear frame between two captions
PAUSE_SPLIT_MS = 1500     # a caption is split where the speaker stops this long, so it is not on screen over silence

_CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
_CJK_BREAKS = "。，、；：？！,.;:?!"


def _ts(ms: int, sep: str = ",") -> str:
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


_SENTENCE_END = ".?!\u2026\u3002\uff1f\uff01"
_CLOSERS = re.compile(r"(?:</i>|[\"'\u201d\u2019\u00bb)\]])+\s*$", re.I)


def closes_caption(text: str) -> bool:
    """True when an editor ended this text with a sentence end (. ? ! and their full-width forms): that is their way of saying "drop it here".
    Closing quotes, brackets and an italics tag after the mark do not hide it, but a sound tag such as [MUSIC PLAYING] has no sentence end and
    is therefore not closed."""
    t = (text or "").strip()
    if t.endswith("]") and not t.endswith(".]") and not t.endswith("!]") and not t.endswith("?]"):
        return False
    t = _CLOSERS.sub("", t).rstrip()
    return t[-1:] in _SENTENCE_END if t else False


def _display_end_ms(seg) -> int:
    """The editor's view of one segment's caption window: a closed caption ends with its speech, one the editor has not closed stays its
    full 6 seconds; never more than 6 seconds from the start."""
    text = getattr(seg, "written_text", "") or ""
    if closes_caption(text):
        return min(seg.end_ms, seg.start_ms + MAX_CAPTION_DISPLAY_MS)
    return seg.start_ms + MAX_CAPTION_DISPLAY_MS


def _is_cjk(text: str) -> bool:
    letters = [c for c in text if not c.isspace()]
    return bool(letters) and sum(1 for c in letters if _CJK.match(c)) / len(letters) > 0.3


def _wrap_lines(text: str, chars: int = MAX_LINE_CHARS) -> list[str]:
    """Greedy word-wrap (never mid-word) at the line limit. Chinese, Japanese and Korean are cut by characters, at a
    punctuation mark when one is close to the limit."""
    text = " ".join(text.split())
    if not text:
        return []
    if _is_cjk(text):
        limit = MAX_LINE_CHARS_CJK if chars >= MAX_LINE_CHARS else SHORT_LINE_CHARS_CJK
        lines, rest = [], text
        while len(rest) > limit:
            cut = limit
            for i in range(limit, limit - 7, -1):
                if rest[i - 1] in _CJK_BREAKS:
                    cut = i
                    break
            lines.append(rest[:cut].strip())
            rest = rest[cut:].strip()
        if rest:
            lines.append(rest)
        return lines
    lines, current = [], ""
    for word in text.split(" "):
        candidate = f"{current} {word}".strip()
        if len(candidate) <= chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _wrap_caption_text(text: str) -> str:
    """All of a segment's text, wrapped to the line limit. (Delivery cuts it into captions of two lines each.)"""
    lines = _wrap_lines(text)
    return "\n".join(lines) if lines else text


def _groups(text: str, max_lines: int = MAX_LINES, chars: int = MAX_LINE_CHARS) -> list[str]:
    """The text as captions of at most `max_lines` lines each, ending a two-line caption at a comma or full stop when
    one falls on the first line rather than splitting a clause in half."""
    lines = _wrap_lines(text, chars)
    groups, i = [], 0
    while i < len(lines):
        take = lines[i:i + max_lines]
        if len(take) == max_lines > 1 and i + max_lines < len(lines):
            ends_clause = lambda l: l.rstrip()[-1:] in _CJK_BREAKS            # noqa: E731
            if ends_clause(take[0]) and not ends_clause(take[1]):
                take = take[:1]
        groups.append("\n".join(take))
        i += len(take)
    return groups


def _speaker_included(job: Job, seg) -> bool:
    """A real, explicit exclusion, not a re-transcription - see
    Job.speaker_subtitle_included's own docstring. A segment with no
    speaker_id (diarization never ran, or it's a gap) is always included;
    a speaker_id missing from the dict is included by default too - only
    a human explicitly toggling a speaker off in Ereri ever removes their
    lines from the delivered caption file (e.g. a documentary that wants
    the local Swahili subject subtitled but not the English narrator)."""
    speaker = getattr(seg, "speaker_id", None)
    if not speaker:
        return True
    return getattr(job, "speaker_subtitle_included", {}).get(speaker, True)


_TAG = re.compile(r"(\[[^\[\]]+\])")
_TAGGED = re.compile(r"\[[^\[\]]+\][.,;:!?…)]*")
_LEAD_PUNCT = re.compile(r"^([.,;:!?…)]+)\s*")


def _lift_punctuation(parts: list[str]) -> list[str]:
    """A comma or full stop right after a [TAG] belongs to the tag, not to the words that follow it (or to a caption of
    its own): "[INAUDIBLE], we" is the caption "[INAUDIBLE]," then "we"."""
    out: list[str] = []
    for part in parts:
        m = _LEAD_PUNCT.match(part)
        if m and out and _TAG.match(out[-1]):
            out[-1] += m.group(1)
            part = part[m.end():]
        if part:
            out.append(part)
    return out


def _pieces(paragraphs: list[str], break_after: bool, shape: Shape = STANDARD) -> list[tuple[str, bool]]:
    """A segment's text as captions, each with whether the editor closed it. A sound tag, anything in [square
    brackets] such as [MUSIC PLAYING], is a caption of its own and the only thing on screen while it shows: it never
    shares a caption with the words before or after it, and it is never closed early, so it stays until the speech
    comes back or another sound starts, or for 6 seconds."""
    pieces: list[tuple[str, bool]] = []
    for k, para in enumerate(paragraphs):
        last_para = k == len(paragraphs) - 1
        parts = _lift_punctuation([part.strip() for part in _TAG.split(para) if part.strip()])
        for m, part in enumerate(parts):
            groups = _groups(part, *shape)
            if _TAGGED.fullmatch(part):
                pieces.extend((g, False) for g in groups)
                continue
            for j, g in enumerate(groups):
                last_group = j == len(groups) - 1
                closed = last_group and m == len(parts) - 1 and (not last_para or break_after or closes_caption(para))
                pieces.append((g, closed or (last_group and closes_caption(g))))
    return pieces


def _word_times(seg, tokens: list[str]) -> list[list[int]]:
    """When each spoken word of a caption is said, as [start_ms, end_ms] per word, so the word being spoken can be lit
    at the right moment. They come from the recogniser's own word times. A word that was corrected or translated takes
    the time of the word at the same place in the sentence; a segment with no word times is spread over its real speech
    by word length."""
    n = len(tokens)
    if not n:
        return []
    words = [w for w in (getattr(seg, "words", None) or []) if w.end_ms >= w.start_ms]
    if words:
        m = len(words)
        out = []
        for k in range(n):
            a, b = k * m / n, (k + 1) * m / n                     # this word's stretch of the recogniser's word axis
            i, j = min(int(a), m - 1), min(max(math.ceil(b) - 1, 0), m - 1)
            start = words[i].start_ms + (a - i) * (words[i].end_ms - words[i].start_ms)
            end = words[j].start_ms + (b - j) * (words[j].end_ms - words[j].start_ms)
            out.append([round(start), round(max(end, start + 1))])
        return out
    weights = [len(t) + 1 for t in tokens]
    heard = word_sync.refine(seg.start_ms, seg.end_ms, weights, getattr(seg, "voiced", None) or [])
    if heard:                                              # the words are shared out over where the speech really is
        return heard
    total, span, at = sum(weights), max(seg.end_ms - seg.start_ms, 1), 0
    out = []
    for w in weights:
        out.append([round(seg.start_ms + span * at / total), round(seg.start_ms + span * (at + w) / total)])
        at += w
    return out


def _hold(words: list[list[int]]) -> list[list[int]]:
    """A short pause between two words keeps the first lit until the next starts, so the highlight does not flicker."""
    return [[s, max(e, min(words[i + 1][0], e + 250)) if i + 1 < len(words) else e] for i, (s, e) in enumerate(words)]


def _spread(seg, pieces: list[tuple[str, bool]], chars: int = MAX_LINE_CHARS) -> list[list]:
    """One segment's captions as [start, end, text, closed, word times], its time shared out by text length."""
    span = max(seg.end_ms - seg.start_ms, MIN_CAPTION_MS)
    weights = [max(1, len(g.replace("\n", ""))) for g, _ in pieces]
    spoken = [not _TAG.fullmatch(g.strip()) for g, _ in pieces]
    times = _word_times(seg, [tok for (g, _), s in zip(pieces, spoken, strict=True) for tok in (g.split() if s else [])])
    rows, t, k = [], float(seg.start_ms), 0
    for (g, closed), w, s in zip(pieces, weights, spoken, strict=True):
        share = span * w / sum(weights)
        n = len(g.split()) if s else 0
        rows.append([round(t), round(t + share), g, closed, times[k:k + n]])
        k, t = k + n, t + share
    return _on_the_words(seg, rows, chars)


def _at_pauses(row: list, chars: int) -> list[list]:
    """A caption the speaker pauses in the middle of, as one caption per stretch of speech."""
    g, closed, times = row[2], row[3], row[4]
    tokens = g.split()
    if len(tokens) != len(times) or _is_cjk(g):
        return [row]
    cuts = [i for i in range(1, len(times)) if times[i][0] - times[i - 1][1] >= PAUSE_SPLIT_MS]
    out = []
    for a, b in zip([0, *cuts], [*cuts, len(tokens)], strict=True):
        part = "\n".join(_wrap_lines(" ".join(tokens[a:b]), chars))
        out.append([times[a][0], times[b - 1][1], part, closed if b == len(tokens) else True, times[a:b]])
    return out


def _on_the_words(seg, rows: list[list], chars: int = MAX_LINE_CHARS) -> list[list]:
    """Where the recogniser heard the words, a caption starts on its first word and ends on its last (the way the
    leading caption services time them), and a sound tag fills the gap before the words that follow it."""
    if not (getattr(seg, "words", None) or getattr(seg, "voiced", None)):
        return rows                                           # no real speech times: keep the even share
    for row in rows:
        if row[4]:
            row[0], row[1] = row[4][0][0], max(row[4][-1][1], row[4][0][0] + 1)
    rows = [part for row in rows for part in (_at_pauses(row, chars) if row[4] else [row])]
    for i, row in enumerate(rows):
        if not row[4]:
            before = rows[i - 1][1] if i else seg.start_ms
            after = rows[i + 1][0] if i + 1 < len(rows) else seg.end_ms
            row[0] = min(max(before, seg.start_ms), max(after - 1, seg.start_ms))
            row[1] = max(after, row[0] + 1)
    return rows


def layout(lines: int | str | None = None, chars: int | str | None = None) -> tuple[int, int]:
    """A caption layout a customer can ask for: one or two lines, standard (42) or short (32) lines. Anything else is
    the standard two lines of 42 characters."""
    n = 1 if str(lines) == "1" else MAX_LINES
    c = SHORT_LINE_CHARS if str(chars) == str(SHORT_LINE_CHARS) else MAX_LINE_CHARS
    return n, c


def build_cues(job: Job, source: bool = False, shape: Shape = STANDARD) -> list[tuple[int, int, str]]:
    """The captions to deliver, as (start_ms, end_ms, text) in time order, by the module's rules."""
    return [(s, e, text) for s, e, text, _ in timed_cues(job, source, shape)]


def timed_cues(job: Job, source: bool = False, shape: Shape = STANDARD) -> list[tuple[int, int, str, list[list[int]]]]:
    """build_cues() with when each caption's words are spoken: (start_ms, end_ms, text, [[start, end], ...]).

    source_final_text, not source_transcript - a human's correction to the ASR output must win here too, same as
    final_text already does for the translated side."""
    raw: list[list] = []
    included = [seg for seg in job.segments if _speaker_included(job, seg)]
    for n, seg in enumerate(included):
        text = (seg.source_final_text if source else seg.written_text).strip()
        if not text:
            continue
        # a paragraph break the editor put after this text (inside it, or right before the next segment) closes its caption
        following = next((o for o in included[n + 1:] if (o.source_final_text if source else o.written_text).strip()), None)
        break_after = bool(following is not None and getattr(following, "para_start_source" if source else "para_start_target", False))
        paragraphs = [p for p in re.split(r"\n\n+", text) if p.strip()]
        pieces = _pieces(paragraphs, break_after, shape)
        if not pieces:
            continue
        raw.extend(_spread(seg, pieces, shape[1]))
    raw.sort(key=lambda c: c[0])
    media_end = int(getattr(job, "source_duration_ms", 0) or 0)
    cues: list[tuple[int, int, str, list[list[int]]]] = []
    for i, (start, end, text, closed, words) in enumerate(raw):
        next_start = raw[i + 1][0] if i + 1 < len(raw) else None
        if closed:
            chars = len(text.replace("\n", ""))
            wanted = max(MIN_CAPTION_MS, math.ceil(chars / READING_CPS * 1000))     # time to read it comfortably
            end = max(end, start + wanted)                                           # extend for reading ...
        else:
            end = start + MAX_CAPTION_DISPLAY_MS                                     # not closed by the editor: it stays its full time ...
        if next_start is not None:
            end = min(end, max(start + 1, next_start - CUE_GAP_MS))                  # ... but only into silence
        end = min(end, start + MAX_CAPTION_DISPLAY_MS)                               # never past 6 seconds
        if media_end and start < media_end:
            end = min(end, media_end)                                                # and never past the end of the media
        cues.append((start, max(end, start + 1), text, _hold(words)))
    return cues


def cue_dicts(job: Job, source: bool = False) -> list[dict]:
    """The same captions for the live preview in the browser, with when each word is spoken ("w") for the Social look. A
    caption marked "top" moves to the top of the picture while the video has its own text or a graphic at the bottom
    (see kauli/screen_text.py)."""
    ranges = getattr(job, "top_ranges", None)
    return [{"s": s, "e": e, "t": t, "top": is_top(s, e, ranges), **({"w": w} if w else {})}
            for s, e, t, w in timed_cues(job, source)]


def to_srt(job: Job, source: bool = False, shape: Shape = STANDARD) -> str:
    cues = build_cues(job, source, shape)
    return "\n".join(f"{i}\n{_ts(s)} --> {_ts(e)}\n{text}\n" for i, (s, e, text) in enumerate(cues, start=1))


VTT_TOP = " line:8% position:50% align:center"          # the top of the picture, clear of a lower-third


def to_vtt(job: Job, source: bool = False, shape: Shape = STANDARD) -> str:
    out = ["WEBVTT", ""]
    ranges = getattr(job, "top_ranges", None)
    for s, e, text in build_cues(job, source, shape):
        out.append(f"{_ts(s, '.')} --> {_ts(e, '.')}{VTT_TOP if is_top(s, e, ranges) else ''}")
        out.append(text)
        out.append("")
    return "\n".join(out)
