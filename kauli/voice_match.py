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


# where a voice counts as high or low for its gender (Hz), and how fast is fast (letters of speech a second)
HIGH_PITCH = {"male": 135.0, "female": 215.0}
LOW_PITCH = {"male": 108.0, "female": 190.0}
FAST_PACE = 15.0


def _fit(voice: dict, traits: dict) -> float:
    """How well a voice's character matches how this speaker sounds, on top of how well it suits dubbing."""
    gender, pitch, pace = traits.get("gender"), traits.get("pitch"), traits.get("pace")
    age = str(voice.get("age") or "").lower().replace("-", "_").replace(" ", "_")
    use = str(voice.get("use_case") or "").lower().replace(" ", "_")
    score = 0.0
    if pitch and gender in HIGH_PITCH:
        young = pitch >= HIGH_PITCH[gender] and age == "young"
        grown = pitch <= LOW_PITCH[gender] and age in ("middle_aged", "old")
        score += 2.0 if young or grown else 0.0
    if pace and pace >= FAST_PACE and use in ("conversational", "social_media"):
        score += 1.0
    return score


def _why(voice: dict, traits: dict) -> str:
    gender, pitch, pace = traits.get("gender"), traits.get("pitch"), traits.get("pace")
    heard = [f"sounds {gender}" if gender in HIGH_PITCH else "pitch not clear enough to tell"]
    if pitch and gender in HIGH_PITCH:
        heard.append("higher voice" if pitch >= HIGH_PITCH[gender] else
                     "deeper voice" if pitch <= LOW_PITCH[gender] else "mid-range voice")
    if pace and pace >= FAST_PACE:
        heard.append("talks fast")
    label = ", ".join(str(voice[k]).replace("_", " ") for k in ("gender", "age", "accent") if voice.get(k))
    return f"The speaker {', '.join(heard)}." + (f" This voice: {label}." if label else "")


def recommend(speakers: list[dict], voices: list[dict], language: str) -> list[dict]:
    """Kauli's voice recommendation: one voice for each speaker, with the reason.

    `speakers` are dicts with an id and, where known, name, gender ("male"/"female"), pitch (Hz), pace (letters a
    second) and lines. Labels that carry the same name are the same person and get the same voice. The speakers with
    most lines choose first, and no voice is used twice while there is another that fits the speaker's gender."""
    if not voices:
        return []
    people: dict[str, list[dict]] = {}
    for sp in speakers:
        people.setdefault(str(sp.get("name") or "").strip().lower() or f"#{sp['id']}", []).append(sp)
    order = sorted(people.values(), key=lambda g: (-sum(s.get("lines") or 0 for s in g), g[0]["id"]))
    used: dict[str, int] = {}
    out = []
    for group in order:
        main = max(group, key=lambda s: (s.get("gender") in HIGH_PITCH, s.get("lines") or 0))
        gender = main.get("gender") if main.get("gender") in HIGH_PITCH else None
        pool = [v for v in voices if gender and str(v.get("gender") or "").lower() == gender] or voices
        choice = min(pool, key=lambda v: (used.get(v["id"], 0), -(_score(v, language) + _fit(v, main)),
                                          str(v.get("name") or "").lower()))
        used[choice["id"]] = used.get(choice["id"], 0) + 1
        out += [{"speaker": s["id"], "voice": choice["id"], "reason": _why(choice, main)} for s in group]
    return sorted(out, key=lambda r: r["speaker"])


def choose_voices(speakers: dict[str, str | None], voices: list[dict], language: str) -> dict[str, str]:
    """A voice id for each speaker, when all that is known is how they sound: `speakers` maps a speaker id to
    "male", "female" or None."""
    picked = recommend([{"id": s, "gender": g} for s, g in speakers.items()], voices, language)
    return {r["speaker"]: r["voice"] for r in picked}
