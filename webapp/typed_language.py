"""Orders transcribed by hand (no speech model for the language) may be typed in another language: Swahili typed for
Kikuyu audio, say. The segment records which language its text is in, and translation goes from that language."""
from __future__ import annotations

TYPED_IN_CHOICES = ("sw",)


def nothing_to_translate(seg) -> bool:
    """A silent stretch with no tag, or a segment nobody has typed into yet."""
    return not (seg.source_final_text or "").strip()


def source_for(order, seg) -> str:
    """The language to translate from: what the text was typed in (hand-typed orders only), else the order language."""
    return (seg.source_language if order["asr"] == "manual" else None) or order["source_lang"]


def mark(job, order, typed_in: str) -> None:
    """Record that the typed text is in typed_in ("sw") on every typed speech segment. Ignored with a speech model."""
    if typed_in not in TYPED_IN_CHOICES or order["asr"] != "manual":
        return
    for seg in job.segments:
        if getattr(seg, "segment_type", "speech") != "gap" and not nothing_to_translate(seg):
            seg.source_language = typed_in
