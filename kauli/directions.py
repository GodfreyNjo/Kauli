"""Notes to the voice that an editor writes into a line, in brackets.

    [LAUGHS]  [sighs]  [whispering]  [ON PHONE]     square brackets that say how someone sounds
    (imitating a woman's voice)                      round brackets that say how to say what follows

They are performed by a voice that can act them and are never read out. Square brackets that caption a sound in the
recording ([MUSIC PLAYING], [APPLAUSE]) are not directions, and round brackets with ordinary words in them are part of
the sentence. Pure functions, no I/O.
"""
from __future__ import annotations

import re

_HOW = re.compile(r"laugh|sigh|whisper|shout|yell|cry|crie|sob|gasp|chuckl|giggl|cough|clears? (?:his |her )?throat|"
                  r"angr|sad|happy|excit|sarcas|nervous|scared|singing|voice|imitat|mimic|tone|soft|loud|quiet|slow|"
                  r"quick|breath|on (?:the )?phone|surpris|shocked|plead|teasing|flirt|annoyed|calmly|firmly|confused|"
                  r"begging|smug|bragging|groggy|sleepy|panicked|furious|playful|dramatic|proudly|worried|alarmed|upset|"
                  r"serious|coldly|disgust|mocking|sweetly|tender|impatient|frustrat|suspicious|disbelief|embarrass|"
                  r"hesita|enthusias|relieved|bored|tired|tipsy|drunk|gently|sternly|smooth|disappoint|cheerful|persuasive",
                  re.I)
_SOUND = re.compile(r"music|applause|audience|crowd|noise|logo|silence|inaudible|sound|muziki|makofi", re.I)
_SQUARE = re.compile(r"\[([^\[\]]{2,80})\]")
_ROUND = re.compile(r"\(([^()]{2,80})\)")
_SPELLING = ((re.compile(r"\b[ei]mitat\w*", re.I), "imitating"),
             (re.compile(r"\blaught?er\b|\blaughing\b", re.I), "laughs"),
             (re.compile(r"\bsighing\b", re.I), "sighs"), (re.compile(r"\bon phone\b", re.I), "on the phone"))
# a second speaker's label typed inside a line ("... GUEST: I came yesterday."): who speaks, not something to say
_INNER_LABEL = re.compile(r"(?:^|(?<=[.?!\"\n]))\s*[A-Z][A-Z'\-]{2,}(?: [A-Z'\-]+){0,2}:(?=\s)")


def _cue(note: str) -> str | None:
    """The direction a bracket's words give, or None when they are not one."""
    for pattern, better in _SPELLING:
        note = pattern.sub(better, note)
    if _SOUND.search(note) or not _HOW.search(note):
        return None
    return re.sub(r"\s+", " ", note).strip().lower()


def as_tags(text: str) -> str:
    """The line with each direction written as the dubbing tag {e:...} the voices understand, and with speaker labels
    inside the line removed. Sound captions and ordinary brackets are left as they are."""
    def tag(m: re.Match) -> str:
        cue = _cue(m.group(1))
        return f"{{e:{cue}}}" if cue else m.group(0)

    text = _INNER_LABEL.sub(" ", text or "")
    return re.sub(r"[ \t]+", " ", _ROUND.sub(tag, _SQUARE.sub(tag, text))).strip()


def without_notes(text: str) -> str:
    """The line as a viewer reads it: round-bracket notes to the voice are taken out. Square-bracket captions stay."""
    cleaned = _ROUND.sub(lambda m: "" if _cue(m.group(1)) else m.group(0), text or "")
    return text if cleaned == text else re.sub(r"[ \t]{2,}", " ", cleaned).strip()
