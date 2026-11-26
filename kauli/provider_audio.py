"""Keeping each voice provider's audio when an order moves to another provider, and bringing it back on the way back.

Making every line again with another provider costs time and, with ElevenLabs, credits. When an order is switched from
provider A to B, A's audio is not thrown away: for every line that is up to date its file, timing and voice are written
down under A's name, together with a fingerprint of what the line was (its words, its window and the speaker's voice).
Switching back to A, a line whose fingerprint still matches simply takes its old audio again; only lines that were
edited in the meantime are made again.

The files themselves stay where they were made (every version of a line has its own file name). They are removed 48
hours after the customer has the order and has not asked for changes (see webapp/draft_audio.py).
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

FIELDS = ("audio_path", "natural_ms", "rendered_duration_ms", "voice_id", "time_stretch_pct", "review_reasons")
Fingerprint = Callable[[object, object], str]


def _copy(value):
    return list(value) if isinstance(value, list) else value


def _speech(job):
    return [s for s in job.segments if s.segment_type != "gap" and not s.retain_original]


def keep(job, provider: str, fingerprint: Fingerprint) -> int:
    """Write down `provider`'s audio and speaker voices as they are now. Returns how many lines were kept."""
    lines = {}
    for seg in _speech(job):
        if seg.audio_path and not seg.audio_stale and Path(seg.audio_path).exists():
            saved = {f: _copy(getattr(seg, f)) for f in FIELDS}
            lines[seg.segment_id] = {**saved, "fingerprint": fingerprint(job, seg)}
    job.provider_audio[provider] = {"lines": lines, "voices": {"names": dict(job.speaker_voice_names),
                                                              "files": dict(job.speaker_voices)}}
    return len(lines)


def restore_voices(job, provider: str) -> bool:
    """Give the speakers the voices they had with `provider`. False when nothing was kept for it."""
    kept = job.provider_audio.get(provider)
    if not kept:
        return False
    job.speaker_voice_names = dict(kept["voices"]["names"])
    job.speaker_voices = dict(kept["voices"]["files"])
    return True


def restore_lines(job, provider: str, fingerprint: Fingerprint) -> int:
    """Take back the kept audio of every line that is still what it was (and whose file is still there). Those lines
    are marked up to date; the rest are left for the caller to make again. Returns how many lines were taken back."""
    lines = (job.provider_audio.get(provider) or {}).get("lines", {})
    taken = 0
    for seg in _speech(job):
        old = lines.get(seg.segment_id)
        if not old or not Path(old["audio_path"]).exists() or old["fingerprint"] != fingerprint(job, seg):
            continue
        for field_name in FIELDS:
            setattr(seg, field_name, _copy(old[field_name]))
        seg.audio_stale = False
        taken += 1
    return taken
