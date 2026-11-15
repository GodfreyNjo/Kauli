"""More ways to deliver the same captions (kauli/subtitles.py decides what the captions are; this only writes them out):

  TTML  - the XML standard behind broadcast and many web and streaming players
  SBV   - what YouTube's caption uploader reads
  ASS   - a styled caption file, used to burn captions into a video in one of the looks below

Looks for burned-in captions:
  classic - clean white text with an outline, low in the picture
  social  - big bold text a little higher up (clear of social apps' buttons) where each word lights up as it is spoken
  box     - bold text on a dark box, easiest to read over busy pictures

The word-by-word timing is spread over each caption by word length. It is a close match to speech, not a promise of exact timing.
"""
from __future__ import annotations

import re
from xml.sax.saxutils import escape

from .screen_text import is_top
from .subtitles import build_cues, timed_cues

STYLES = {
    "default": "Default", "minimal": "Minimal", "highlight": "Highlight", "underline": "Underlined", "shadow": "Shadow",
    "social": "Social: words light up as they are spoken", "oneword": "One word: a single big word at a time",
    "classic": "Classic", "box": "Bold on a dark box",
}
PICKER = ("default", "minimal", "highlight", "underline", "shadow", "social", "oneword")   # what a customer chooses from
DESCRIPTIONS = {
    "default": "Dark background, white text.", "minimal": "Clean and simple.", "highlight": "Yellow background, black text.",
    "underline": "Underlined text style.", "shadow": "Text with shadow.", "social": "Each word lights up as it is spoken.",
    "oneword": "One big word at a time, in your colour, like short videos on social media.",
}

# A look can carry a highlight colour (the lit word) and a size for the place it will be posted. A choice made with either
# is written "look-format-COLOUR", for example "oneword-vertical-FF2D95"; a plain look name means the video's own size
# and yellow.
COLORS = {
    "yellow": "FFE500", "green": "39FF14", "pink": "FF2D95", "blue": "00B2FF", "orange": "FF8A00", "red": "FF3B30",
    "white": "FFFFFF",
}
DEFAULT_COLOR = "FFE500"
COLOR_LOOKS = ("social", "oneword")                                  # the looks that use the highlight colour
FORMATS = {
    "original": ("Same as my video", None),
    "vertical": ("Vertical 9:16 (TikTok, Reels, Shorts)", (1080, 1920)),
    "square": ("Square 1:1 (Instagram, Facebook, LinkedIn)", (1080, 1080)),
    "portrait": ("Portrait 4:5 (Instagram and Facebook feed)", (1080, 1350)),
    "landscape": ("Landscape 16:9 (YouTube, X, LinkedIn)", (1920, 1080)),
}
_HEX = re.compile(r"[0-9A-Fa-f]{6}")


def picker() -> list[tuple[str, str, str]]:
    """The looks a customer can choose from, in order: [(key, name, one-line description)]."""
    return [(k, STYLES[k].split(":")[0], DESCRIPTIONS[k]) for k in PICKER]


def variant(look: str, fmt: str = "original", color: str = DEFAULT_COLOR) -> str:
    """The one name for a look with its format and colour (the plain look name when both are the standard ones)."""
    color = (color or DEFAULT_COLOR).upper()
    return look if fmt == "original" and color == DEFAULT_COLOR else f"{look}-{fmt}-{color}"


def parse_variant(value: str) -> tuple[str, str, str]:
    """(look, format, COLOUR) from a name made by variant(); a plain look name gives the standard format and colour."""
    parts = str(value).split("-")
    if len(parts) == 3 and _HEX.fullmatch(parts[2]):
        return parts[0], parts[1], parts[2].upper()
    return str(value), "original", DEFAULT_COLOR


def valid_variant(value) -> bool:
    look, fmt, _color = parse_variant(value)
    return look in STYLES and fmt in FORMATS and variant(look, fmt, _color) == value


class Looks(dict):
    """The looks (key -> name) that also recognises a look chosen with a format and a colour, such as "social-square-39FF14"."""

    def __contains__(self, key) -> bool:
        return valid_variant(key)


def output_size(fmt: str, width: int, height: int) -> tuple[int, int]:
    """The size of the finished video: the social size asked for, or the video's own (made even, which video needs)."""
    size = FORMATS.get(fmt, FORMATS["original"])[1]
    return size or (max(width - width % 2, 2), max(height - height % 2, 2))


def video_filter(ass_path: str, size: tuple[int, int] | None = None) -> str:
    """The ffmpeg filter that burns the captions in. For a social size the picture is re-framed: the video sits in the
    middle at full width or height, over a blurred copy of itself that fills the rest, as posts on social media usually do."""
    burn = f"ass='{ass_path}'"
    if not size:
        return burn
    w, h = size
    fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    fill = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=28:6"
    return f"split[a][b];[a]{fill}[bg];[b]{fit}[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,{burn}"


def _clock(ms: int, sep: str = ".") -> str:
    ms = max(int(ms), 0)
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, milli = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{milli:03d}"


def to_sbv(job, source: bool = False) -> str:
    out = []
    for s, e, text in build_cues(job, source):
        h1, h2 = _clock(s)[1:], _clock(e)[1:]                  # YouTube writes the hour without its leading zero: 0:00:01.000
        out.append(f"{h1},{h2}\n{text}\n")
    return "\n".join(out)


def to_ttml(job, lang: str = "en", source: bool = False) -> str:
    ranges = getattr(job, "top_ranges", None)
    paras, any_top = [], False
    for s, e, text in build_cues(job, source):
        body = "<br/>".join(escape(line) for line in text.split("\n"))
        top = is_top(s, e, ranges)
        any_top = any_top or top
        region = (' region="rTop"' if top else ' region="rBottom"') if ranges else ""
        paras.append(f'      <p begin="{_clock(s)}" end="{_clock(e)}" style="s1"{region}>{body}</p>')
    layout = ('    <layout>\n'
              '      <region xml:id="rBottom" tts:origin="10% 68%" tts:extent="80% 27%" tts:displayAlign="after" tts:textAlign="center"/>\n'
              '      <region xml:id="rTop" tts:origin="10% 5%" tts:extent="80% 27%" tts:displayAlign="before" tts:textAlign="center"/>\n'
              '    </layout>\n') if ranges else ""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<tt xml:lang="{escape(lang)}" xmlns="http://www.w3.org/ns/ttml" xmlns:tts="http://www.w3.org/ns/ttml#styling">\n'
            '  <head>\n    <styling>\n'
            '      <style xml:id="s1" tts:color="white" tts:textAlign="center" tts:fontSize="100%" tts:textOutline="black 1px"/>\n'
            '    </styling>\n' + layout + '  </head>\n  <body>\n    <div>\n' + "\n".join(paras) + "\n    </div>\n  </body>\n</tt>\n")


# ---------------------------------------------------------------------------------------------------- styled captions (ASS)
def _ass_time(ms: int) -> str:
    ms = max(int(ms), 0)
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, milli = divmod(rest, 1000)
    return f"{h}:{m:02d}:{s:02d}.{milli // 10:02d}"


def _clean(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")")


def _word_spans(flat: list[str], duration_ms: int, words=None, start: int = 0) -> list[tuple[int, int]]:
    """When each word is spoken, in ms from the start of its caption: the real times when they are known (`words`:
    [start, end] in ms for each word, `start`: where the caption begins), else spread by word length over the caption."""
    if words and len(words) == len(flat):
        return [(max(0, int(a) - start), max(1, int(b) - start)) for a, b in words]
    weights = [len(w) + 1 for w in flat]
    total_cs = max(int(duration_ms * 0.85 / 10), len(flat))
    spans, at = [], 0
    for share in (max(1, round(total_cs * w / sum(weights))) for w in weights):
        spans.append((at, at + share * 10))
        at += share * 10
    return spans


def _karaoke(text: str, duration_ms: int, words=None, start: int = 0, lit: str = "&H00E5FF&") -> str:
    """The words are white, and only the word being spoken is lit (in the chosen colour, yellow unless asked): each word
    switches on as it starts and back off as it ends."""
    lines = [ln.split() for ln in _clean(text).split("\n")]
    flat = [w for ln in lines for w in ln]
    if not flat:
        return ""
    spans = _word_spans(flat, duration_ms, words, start)
    out, i = [], 0
    for ln in lines:
        out.append(" ".join(f"{{\\t({a},{a + 1},\\1c{lit})\\t({b},{b + 1},\\1c{_UNLIT})}}{w}"
                            for w, (a, b) in zip(ln, spans[i:i + len(ln)], strict=True)))
        i += len(ln)
    return "\\N".join(out)


_PUNCT = ".,;:!?…\"“”"


def _units(tokens: list[str]) -> list[tuple[int, int, str]]:
    """The words grouped so that a [bracketed tag] stays whole: [(first word, last word, text)]. A bracket that never closes
    is just a word."""
    out, i = [], 0
    while i < len(tokens):
        j = i
        if tokens[i].startswith("[") and "]" not in tokens[i]:
            close = next((k for k in range(i + 1, len(tokens)) if "]" in tokens[k]), None)
            j = i if close is None else close
        out.append((i, j, " ".join(tokens[i:j + 1])))
        i = j + 1
    return out


MIN_WORD_MS = 140            # a word is on the screen for at least this long, even when the words are close together


def _one_word_events(s: int, e: int, text: str, words, place: str) -> list[list]:
    """The One word look: each word is a caption of its own, big, in the chosen colour, popping in as it is spoken and
    staying until the next word (a little over a second at most), so only one word is ever on the screen. Anything in
    [square brackets], such as [APPLAUSE] or [SPEAKING IN TONGUES], is never split: it shows whole, as one caption."""
    tokens = _clean(text).split()
    spans = _word_spans(tokens, e - s, words, s)
    units, out = _units(tokens), []
    for n, (first, _last, unit) in enumerate(units):
        sound = unit.startswith("[")
        word = unit.rstrip(_PUNCT) if sound else unit.strip(_PUNCT + "-–—")
        if not word:
            continue
        begin = s + spans[first][0]
        nxt = s + spans[units[n + 1][0]][0] if n + 1 < len(units) else e
        end = max(min(nxt, begin + (3000 if sound else 1200)), begin + 150)
        out.append([begin, end, place, word])
    return out


def _one_word_lines(events: list[list], color: str) -> list[str]:
    """The One word captions in order, one at a time: a word that comes before the last one has had its moment waits for
    it (words said in a rush are shown one after another, not on top of each other), and each is on the screen for at
    least MIN_WORD_MS, then gives way to the next."""
    tag = "{\\1c" + _lit(color) + "\\fscx120\\fscy120\\t(0,90,\\fscx100\\fscy100)}"
    seq, cursor = [], 0
    for begin, end, place, word in events:
        begin = max(begin, cursor)
        if seq:
            seq[-1][1] = min(seq[-1][1], begin)
        seq.append([begin, max(end, begin + MIN_WORD_MS), place, word])
        cursor = begin + MIN_WORD_MS
    return [f"Dialogue: 0,{_ass_time(b)},{_ass_time(e)},{p},,0,0,0,,{tag}{w.upper()}" for b, e, p, w in seq]


def _lit(color: str) -> str:
    """An ASS inline colour (\\1c) from a web colour such as FF2D95 (ASS writes the colours blue first)."""
    c = (color or DEFAULT_COLOR).upper()
    return f"&H{c[4:6]}{c[2:4]}{c[0:2]}&"


_WHITE, _BLACK = "&H00FFFFFF", "&H00000000"
_UNLIT = "&HFFFFFF&"                             # the words that are not being spoken (white), as a \\1c colour


def _look(size, **kw):
    """One caption look: text size (share of the picture height), colours (ASS &HAABBGGRR), a box (border 3) or an
    outline (border 1), a shadow, and how high above the bottom edge it sits."""
    look = dict(primary=_WHITE, outline=_BLACK, back=_BLACK, bold=0, border=1, outline_w=0.004, shadow=0, margin_v=0.07,
                underline=0, size=size)
    look.update(kw)
    look.setdefault("secondary", look["primary"])
    return look


_DARK, _YELLOW = "&H40000000", "&H0000D6FF"
_LOOKS = {
    "classic": _look(0.055, back="&H80000000", shadow=1),
    "social": _look(0.075, bold=-1, outline_w=0.011, margin_v=0.16),          # white words; the spoken one is lit
    "oneword": _look(0.11, bold=-1, outline_w=0.014, margin_v=0.14),          # one big word, in the chosen colour
    "box": _look(0.06, bold=-1, outline="&H30000000", back="&H30000000", border=3, outline_w=0.014, margin_v=0.08),
    "default": _look(0.055, outline=_DARK, back=_DARK, border=3, outline_w=0.012),    # white words on a dark box
    "minimal": _look(0.05),                                                           # clean white words, thin outline
    "highlight": _look(0.055, primary=_BLACK, outline=_YELLOW, back=_YELLOW, bold=-1, border=3, outline_w=0.012,
                       margin_v=0.08),                                                # black words on yellow
    "underline": _look(0.055, outline_w=0.005, underline=-1),                         # white underlined words
    "shadow": _look(0.058, bold=-1, back="&HA0000000", outline_w=0.0015, shadow=4),   # white words, a soft drop shadow
}


def _style_row(name, look, size, h, align, side, margin_v) -> str:
    colours = f"{look['primary']},{look['secondary']},{look['outline']},{look['back']}"
    outline = max(round(h * look["outline_w"], 1), 0.5)
    return (f"Style: {name},Arial,{size},{colours},{look['bold']},0,{look['underline']},0,100,100,0,0,"
            f"{look['border']},{outline},{look['shadow']},{align},{side},{side},{margin_v},1\n")


def _margin(style: str, look: dict, w: int, h: int) -> float:
    """How high above the bottom edge the captions sit. One word sits well up the picture in a tall or square frame,
    clear of the buttons social apps draw at the bottom."""
    return 0.28 if style == "oneword" and h >= w else look["margin_v"]


def to_ass(job, style: str = "default", source: bool = False, width: int = 1280, height: int = 720,
           color: str | None = None) -> str:
    style = style if style in STYLES else "default"
    w, h = max(int(width), 2), max(int(height), 2)
    portrait = h > w
    base = min(w, h) if portrait else h                      # size the text by the short side so a vertical video is not tiny
    side = round(w * 0.06)
    look = _LOOKS[style]
    size = max(round(base * look["size"]), 10)
    top = getattr(job, "top_ranges", None)
    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + _style_row("Default", look, size, h, 2, side, round(h * _margin(style, look, w, h)))
        # the same look at the top of the picture, for the moments the video has its own text or a graphic at the bottom
        + (_style_row("Top", look, size, h, 8, side, round(h * 0.05)) if top else "")
        + "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines, one_word = [], []
    ranges = getattr(job, "top_ranges", None)
    for s, e, text, words in timed_cues(job, source):
        place = "Top" if is_top(s, e, ranges) else "Default"
        if style == "oneword":
            one_word += _one_word_events(s, e, text, words, place)
            continue
        if style == "social":
            body = "{\\fad(80,60)}" + _karaoke(text, e - s, words, s, _lit(color))
        else:
            body = _clean(text).replace("\n", "\\N")
        if body:
            lines.append(f"Dialogue: 0,{_ass_time(s)},{_ass_time(e)},{place},,0,0,0,,{body}")
    return head + "\n".join(lines or _one_word_lines(one_word, color)) + "\n"
