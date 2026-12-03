"""What a piece of contractor work is worth, per finished minute.

Transcription and translation are paid by how hard the recording is. Dubbing editing is paid by how hard it is, the
service level, the kind of content and the kind of client. Voice actors have one rate. The difficulty is read from the
job itself (how many speakers, how fast they talk, how unsure the transcript is, the language and the content), and
staff may set it by hand instead. Every suggestion says why, and staff can type another rate.
"""
from __future__ import annotations

# role -> (lowest, highest) US dollars per finished minute
RANGES = {"transcriber": (0.20, 0.60), "translator": (0.20, 0.60), "dubbing_editor": (0.30, 3.00)}
# roles with one rate
FLAT = {"voice_actor": 2.50, "audio_engineer": 2.00, "reviewer": 0.80, "project_manager": 0.90}

DIFFICULTY = {"easy": ("Easy", 0.10), "normal": ("Normal", 0.45), "hard": ("Hard", 0.75),
              "very_hard": ("Very hard", 1.00)}
LEVELS = {"instant": ("Instant AI", 0.0), "reviewed": ("Reviewed", 0.35), "professional": ("Professional", 0.70),
          "studio": ("Studio", 1.0)}
CONTENT = {"creator": ("YouTube or creator content", 0.20), "corporate": ("Corporate or training", 0.30),
           "podcast": ("Podcast", 0.35), "other": ("Other", 0.40), "documentary": ("Documentary", 0.60),
           "reality": ("Reality or entertainment", 0.80), "film_tv": ("Film or TV drama", 1.0)}
CLIENTS = {"individual": ("Individual or creator", 0.2), "business": ("Business or agency", 0.6),
           "studio_client": ("Production company or broadcaster", 1.0)}
# how much each thing counts toward a dubbing editor's place in the range
EDITOR_WEIGHTS = {"level": 0.40, "difficulty": 0.30, "content": 0.20, "client": 0.10}
_DIFFICULTY_WEIGHTS = {"speakers": 0.25, "pace": 0.20, "unsure": 0.30, "content": 0.15, "language": 0.10}
_HARDER_LANGUAGES = {"sw": 0.6, "ki": 1.0}
_SPEAKER_STEPS = ((1, 0.0), (2, 0.25), (4, 0.6))


def _between(value: float, low: float, high: float) -> float:
    return min(1.0, max(0.0, (value - low) / (high - low)))


def features(job, source_lang: str) -> dict:
    """What the job's transcript says about how hard it is."""
    lines = [s for s in job.segments if s.segment_type != "gap" and s.source_final_text.strip()]
    seconds = sum(s.duration_ms for s in lines) / 1000
    words = sum(len(s.source_final_text.split()) for s in lines)
    confidences = [s.source_confidence for s in lines if s.source_confidence]
    return {"speakers": len({s.speaker_id for s in lines if s.speaker_id}) or 1,
            "words_per_minute": round(words / seconds * 60) if seconds else 0,
            "confidence": round(sum(confidences) / len(confidences), 2) if confidences else None,
            "language": source_lang}


def difficulty(found: dict, content: str) -> tuple[float, list[str]]:
    """How hard a job is from 0 (easy) to 1 (very hard), and what that is based on."""
    speakers, pace, sure = found["speakers"], found["words_per_minute"], found["confidence"]
    parts = {
        "speakers": next((score for most, score in _SPEAKER_STEPS if speakers <= most), 1.0),
        "pace": _between(pace, 130, 190),
        "unsure": 0.4 if sure is None else _between(0.92 - sure, 0.0, 0.32),
        "content": CONTENT.get(content, CONTENT["other"])[1],
        "language": _HARDER_LANGUAGES.get(found["language"], 0.0),
    }
    score = sum(parts[name] * weight for name, weight in _DIFFICULTY_WEIGHTS.items())
    reasons = [f"{speakers} speaker(s)", f"{pace} words a minute" if pace else "pace unknown"]
    if sure is not None:
        reasons.append(f"transcript confidence {round(sure * 100)}%")
    reasons.append(f"source language {found['language']}")
    return round(score, 2), reasons


def suggest(role: str, difficulty_score: float, level: str = "reviewed", content: str = "other",
            client: str = "individual") -> float:
    """The suggested US dollars per finished minute, to the nearest 5 cents."""
    if role not in RANGES:
        return FLAT.get(role, 0.0)
    low, high = RANGES[role]
    if role == "dubbing_editor":
        parts = {"level": LEVELS.get(level, LEVELS["reviewed"])[1], "difficulty": difficulty_score,
                 "content": CONTENT.get(content, CONTENT["other"])[1],
                 "client": CLIENTS.get(client, CLIENTS["individual"])[1]}
        position = sum(parts[name] * weight for name, weight in EDITOR_WEIGHTS.items())
    else:
        position = difficulty_score
    rate = low + (high - low) * min(1.0, max(0.0, position))
    return round(round(rate * 20) / 20, 2)


def explain(role: str, chosen: dict, found_reasons: list[str]) -> str:
    """In one line, why this rate."""
    if role not in RANGES:
        return "One rate for this role."
    hard = f"difficulty {round(chosen['difficulty'] * 100)} out of 100 ({', '.join(found_reasons)})"
    if role != "dubbing_editor":
        return f"By {hard}."
    return (f"{LEVELS[chosen['level']][0]} level, {CONTENT[chosen['content']][0].lower()}, "
            f"{CLIENTS[chosen['client']][0].lower()}, {hard}.")
