"""How Ereri splits a segment's text into word cells.

A comma or full stop belongs to the word (or [TAG]) it follows, so it must never get a cell of its own: "[INAUDIBLE],"
is one cell, and a stray " ." typed after a word joins the word before it."""
from __future__ import annotations

import re

# a whole [TAG] plus the punctuation stuck to it, otherwise any run of non-space characters
_WORD = re.compile(r"\[[^\]]*\][^\s\[]*|\S+")
_LONE_PUNCT = re.compile(r"[.,;:!?…]+")


def split_words(text: str) -> list[str]:
    """Word cells for one paragraph's text (the speaker tag has already been taken off the front)."""
    words: list[str] = []
    for w in _WORD.findall(text):
        if words and _LONE_PUNCT.fullmatch(w):
            words[-1] += w
        else:
            words.append(w)
    return words
