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

from xml.sax.saxutils import escape

from .screen_text import is_top
from .subtitles import build_cues, timed_cues

STYLES = {"default": "Default", "minimal": "Minimal", "highlight": "Highlight", "underline": "Underlined", "shadow": "Shadow",
          "social": "Social: words light up as they are spoken", "classic": "Classic", "box": "Bold on a dark box"}
PICKER = ("default", "minimal", "highlight", "underline", "shadow", "social")      # what a customer chooses from
DESCRIPTIONS = {"default": "Dark background, white text.", "minimal": "Clean and simple.", "highlight": "Yellow background, black text.",
                "underline": "Underlined text style.", "shadow": "Text with shadow.", "social": "Each word lights up as it is spoken."}


def picker() -> list[tuple[str, str, str]]:
    """The looks a customer can choose from, in order: [(key, name, one-line description)]."""
    return [(k, STYLES[k].split(":")[0], DESCRIPTIONS[k]) for k in PICKER]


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


def _karaoke(text: str, duration_ms: int, words=None, start: int = 0) -> str:
    """The words are white, and only the word being spoken is lit in yellow: each word switches on as it starts and back
    off as it ends. The times are the real ones when they are known (`words`: [start, end] in ms for each word, `start`:
    where the caption begins); otherwise they are spread by word length over most of the caption."""
    lines = [ln.split() for ln in _clean(text).split("\n")]
    flat = [w for ln in lines for w in ln]
    if not flat:
        return ""
    if words and len(words) == len(flat):
        spans = [(max(0, int(a) - start), max(1, int(b) - start)) for a, b in words]
    else:
        weights = [len(w) + 1 for w in flat]
        total_cs = max(int(duration_ms * 0.85 / 10), len(flat))
        spans, at = [], 0
        for share in (max(1, round(total_cs * w / sum(weights))) for w in weights):
            spans.append((at, at + share * 10))
            at += share * 10
    out, i = [], 0
    for ln in lines:
        out.append(" ".join(f"{{\\t({a},{a + 1},\\1c{_LIT})\\t({b},{b + 1},\\1c{_UNLIT})}}{w}"
                            for w, (a, b) in zip(ln, spans[i:i + len(ln)], strict=True)))
        i += len(ln)
    return "\\N".join(out)


_WHITE, _BLACK = "&H00FFFFFF", "&H00000000"
_LIT, _UNLIT = "&H00E5FF&", "&HFFFFFF&"          # the word being spoken (yellow), and the others (white), as \\1c colours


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
    "social": _look(0.075, bold=-1, outline_w=0.011, margin_v=0.16),                  # white words; the spoken one is lit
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


def to_ass(job, style: str = "default", source: bool = False, width: int = 1280, height: int = 720) -> str:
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
        + _style_row("Default", look, size, h, 2, side, round(h * look["margin_v"]))
        # the same look at the top of the picture, for the moments the video has its own text or a graphic at the bottom
        + (_style_row("Top", look, size, h, 8, side, round(h * 0.05)) if top else "")
        + "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = []
    ranges = getattr(job, "top_ranges", None)
    for s, e, text, words in timed_cues(job, source):
        place = "Top" if is_top(s, e, ranges) else "Default"
        if style == "social":
            body = "{\\fad(80,60)}" + _karaoke(text, e - s, words, s)
        else:
            body = _clean(text).replace("\n", "\\N")
        if body:
            lines.append(f"Dialogue: 0,{_ass_time(s)},{_ass_time(e)},{place},,0,0,0,,{body}")
    return head + "\n".join(lines) + "\n"
