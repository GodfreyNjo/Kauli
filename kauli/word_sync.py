"""Where the speech really is, so words are timed to it.

When a recording was typed by a person, nobody has timed each word. The best that can be said from the text alone is
"spread the words across the caption", which lands early when the speaker starts late, and drifts at every pause. Here
the audio is listened to once: the loud stretches (someone speaking) are found, and each caption's words are shared out
over those stretches only, skipping the silences. It is still an estimate (the words are not recognised), but pauses
and late starts no longer throw the captions off."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

FRAME_MS = 20
BRIDGE_FRAMES = 6            # a quiet gap shorter than this (120 ms) is a breath inside the speech, not a pause
MIN_FRAMES = 3               # a loud blip shorter than this (60 ms) is a click, not speech
MIN_VOICED_MS = 250


def _runs(mask) -> list[list[int]]:
    """[start_ms, end_ms] for each stretch of loud frames, with tiny gaps bridged and tiny blips dropped."""
    out, i, n = [], 0, len(mask)
    while i < n:
        if not mask[i]:
            i += 1
            continue
        j, quiet = i, 0
        while j < n and (mask[j] or quiet < BRIDGE_FRAMES):
            quiet = 0 if mask[j] else quiet + 1
            j += 1
        end = j - quiet
        if end - i >= MIN_FRAMES:
            out.append([i * FRAME_MS, end * FRAME_MS])
        i = j
    return out


def voiced_intervals(media: Path, cache: Path | None = None) -> list[list[int]]:
    """The stretches of a recording where someone is speaking, as [start_ms, end_ms]. Found from how loud each 20 ms is,
    against the recording's own quiet and loud levels, so a noisy room is not taken for speech. Kept in `cache`."""
    media = Path(media)
    if cache and Path(cache).exists() and Path(cache).stat().st_mtime >= media.stat().st_mtime:
        return json.loads(Path(cache).read_text(encoding="utf-8"))
    cmd = ["ffmpeg", "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    pcm = subprocess.run(cmd, capture_output=True, check=True, timeout=900).stdout
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    hop = 16 * FRAME_MS
    frames = len(samples) // hop
    if frames < 5:
        return []
    rms = np.sqrt((samples[: frames * hop].reshape(frames, hop) ** 2).mean(axis=1))
    db = 20 * np.log10(rms + 1e-6)
    floor, peak = np.percentile(db, 10), np.percentile(db, 98)
    voiced = _runs(db > floor + 0.35 * (peak - floor)) if peak - floor > 6 else []
    if cache:
        Path(cache).write_text(json.dumps(voiced), encoding="utf-8")
    return voiced


def refine(start: int, end: int, weights: list[int], voiced: list[list[int]]) -> list[list[int]] | None:
    """[start_ms, end_ms] for each word of a caption that runs from `start` to `end`: the words share out only the
    stretches where someone is speaking, each in proportion to its weight (its length). None when too little speech was
    found inside the caption to trust, so the caller spreads the words over the whole caption instead."""
    pieces = [(max(a, start), min(b, end)) for a, b in voiced if b > start and a < end]
    pieces = [(a, b) for a, b in pieces if b - a >= 40]
    total = sum(b - a for a, b in pieces)
    if not weights or total < MIN_VOICED_MS or total < 0.25 * (end - start):
        return None

    def at(offset: float, closing: bool) -> int:
        for a, b in pieces:
            if offset < b - a or (closing and offset <= b - a):
                return round(a + offset)
            offset -= b - a
        return pieces[-1][1]

    out, done, whole = [], 0, sum(weights)
    for w in weights:
        a = at(total * done / whole, False)
        done += w
        out.append([a, max(at(total * done / whole, True), a + 1)])
    return out
