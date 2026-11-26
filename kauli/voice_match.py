"""Choosing the most fitting ready-made voice for each speaker of a dub.

A dub that is not using a clone gives every speaker one of the provider's ready-made voices. Giving them all the same
default makes a conversation hard to follow, and a man's lines in a woman's voice sound wrong. So each speaker gets a
voice of their own that suits them: the same gender as they sound (guessed from their pitch, see speaker_gender.py), a
speaking style that suits dubbing, an accent close to the language being dubbed into, and a different voice from every
other speaker of that gender while the provider has enough of them.

It only decides from what the provider says about its voices (gender, accent, age, use), so it is exact where those
labels are and sensible where they are not: a speaker whose gender could not be told simply gets the best voice left.
"""
from __future__ import annotations

# the speaking styles that suit a dub, best first (a voice made for audiobooks or announcements is not)
STYLE_ORDER = ("conversational", "narrative_story", "narration", "interview", "informative_educational")
# the accents closest to the language dubbed into (an English voice with an African accent for Swahili, and so on)
ACCENT_FOR = {"sw": ("african", "kenyan", "south african"), "en": ("american", "british"), "fr": ("french",),
              "es": ("spanish",),
              "de": ("german",), "pt": ("portuguese", "brazilian")}


def _score(voice: dict, language: str) -> float:
    """Higher is a better fit for a dub into `language`."""
    score = 0.0
    use = str(voice.get("use_case") or "").lower().replace(" ", "_")
    if use in STYLE_ORDER:
        score += 3 - STYLE_ORDER.index(use) * 0.4
    if str(voice.get("age") or "").lower() in ("middle_aged", "middle-aged", "middle aged"):
        score += 1.0
    accent = str(voice.get("accent") or "").lower()
    if any(a in accent for a in ACCENT_FOR.get(language, ())):
        score += 2.0
    return score


def choose_voices(speakers: dict[str, str | None], voices: list[dict], language: str) -> dict[str, str]:
    """A voice id for each speaker. `speakers` maps a speaker id to "male", "female" or None (not known); `voices` are
    dicts with at least an id and, where the provider says, gender, accent, age and use_case."""
    if not voices:
        return {}
    ranked = sorted(voices, key=lambda v: (-_score(v, language), str(v.get("name") or "").lower()))
    used: dict[str, int] = {}
    out: dict[str, str] = {}
    for speaker in sorted(speakers):
        gender = speakers[speaker] if speakers[speaker] in ("male", "female") else None
        pool = [v for v in ranked if gender and str(v.get("gender") or "").lower() == gender] or ranked
        choice = min(pool, key=lambda v: used.get(v["id"], 0))       # a voice nobody has yet, else the least used
        out[speaker] = choice["id"]
        used[choice["id"]] = used.get(choice["id"], 0) + 1
    return out
