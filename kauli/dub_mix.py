"""Mixing for the dubbing workstation: put each dubbed line where its window says, level the original sound under it,
    and
draw a waveform for the editor. Built on mixer.py's wav helpers (numpy only).

Two rules differ from mixer.build_timeline, which this replaces for jobs edited in KeDApp:
  * a line may start anywhere its window says, and two different speakers may overlap (people do talk over each other);
  * a speaker's own lines never overlap: a line is cut where that speaker's next line starts, so one voice never
  talks over
    itself (the same guarantee build_timeline gave, per speaker instead of for the whole file).
The original sound under the dub (a retained line, or a gap that carries music or applause) is mixed on its own bed
so the
editor can level it by region without touching the voices.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .mixer import read_wav_mono

BINS_PER_SECOND = 50


@dataclass
class Placement:
    start_ms: int
    path: str
    speaker: str | None = None
    gain_db: float = 0.0
    bed: bool = False           # original sound (a retained line or a gap) rather than a dubbed voice


def db_to_gain(db: float) -> float:
    return float(10 ** (db / 20.0))


def _load(path: str, sample_rate: int) -> np.ndarray:
    data, sr = read_wav_mono(path)
    if sr != sample_rate:
        idx = np.linspace(0, len(data) - 1, max(int(len(data) * sample_rate / sr), 1))
        data = np.interp(idx, np.arange(len(data)), data).astype(np.float32)
    return data


def _lay(track: np.ndarray, data: np.ndarray, start: int, stop: int) -> None:
    end = min(start + len(data), stop, len(track))
    if end > start:
        track[start:end] += data[: end - start]


def _lanes(placements: list[Placement]) -> dict:
    lanes: dict = {}
    for p in sorted(placements, key=lambda p: p.start_ms):
        lanes.setdefault((p.speaker, p.bed), []).append(p)
    return lanes


def load(path: str, sample_rate: int) -> np.ndarray:
    """A wav file as mono samples at `sample_rate`."""
    return _load(path, sample_rate)


def apply_patches(bed: np.ndarray, patches: list[tuple[int, np.ndarray]], sample_rate: int) -> None:
    """Replace stretches of the original-sound bed (each a start in ms and its new sound), with a short fade at both
    edges so no click is heard."""
    for start_ms, clip in patches:
        a = max(0, int(sample_rate * start_ms / 1000))
        n = min(len(clip), len(bed) - a)
        if n <= 0:
            continue
        fade = min(int(sample_rate * 0.02), n // 2)
        weight = np.ones(n, dtype=np.float32)
        if fade:
            weight[:fade] = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            weight[-fade:] = weight[:fade][::-1]
        bed[a:a + n] = bed[a:a + n] * (1.0 - weight) + clip[:n] * weight


def build_stems(placements: list[Placement], total_ms: int, sample_rate: int, regions: list[dict] | None = None,
                underlay: np.ndarray | None = None, patches: list[tuple[int, np.ndarray]] | None = None,
                info: dict | None = None):
    """(voices, bed): the dubbed voices (each speaker's lines never overlap themselves) and the original sound under
    them, levelled by region. `info`, when given, is told the loudest moment the shared factor was taken from.

    Without a separated background, both are scaled by one factor so that together they peak at -3 dBFS, as the whole
    dub always did. With one (`underlay`), the background is the recording's own and is left exactly as it was: not
    lowered, not rescaled, not ducked under the voices. If voices and background together would be too loud, it is the
    voices that come down."""
    total = int(sample_rate * total_ms / 1000)
    voices = np.zeros(total, dtype=np.float32)
    bed = np.zeros(total, dtype=np.float32)
    if underlay is not None:                           # the recording's own background, voices taken out
        bed[: min(total, len(underlay))] = underlay[:total]
    for lane in _lanes(placements).values():
        for i, p in enumerate(lane):
            start = int(sample_rate * p.start_ms / 1000)
            nxt = lane[i + 1].start_ms if i + 1 < len(lane) else total_ms
            stop = min(total, int(sample_rate * nxt / 1000))
            data = _load(p.path, sample_rate) * db_to_gain(p.gain_db)
            if p.bed and underlay is not None:         # the original sound here already has its background in it
                bed[start:min(start + len(data), stop)] = 0
            _lay(bed if p.bed else voices, data, start, stop)
    apply_patches(bed, patches or [], sample_rate)
    bed = apply_regions(bed, regions or [], sample_rate)
    if underlay is not None:
        voices *= _voice_gain_beside(voices, bed)
        return voices, bed
    peak = _combined_peak(voices, bed)
    if info is not None:
        info["peak"] = peak
    factor = (10 ** (-3.0 / 20)) / peak if peak > 0 else 1.0
    voices *= factor                                   # in place: a long dub is large, so no extra copies are made
    bed *= factor
    return voices, bed


def _voice_gain_beside(voices: np.ndarray, bed: np.ndarray, window: int = 2048) -> np.ndarray:
    """A gain for every sample of the voices: they come down only where, just there, voices and an untouched bed would
    together go past -3 dBFS. One loud moment in the music no longer turns every voice in the recording down.
    Worked out a short window at a time from each one's own peak there, and eased between windows."""
    target = 10 ** (-3.0 / 20)
    gains = np.ones(len(voices), dtype=np.float32)
    n = (min(len(voices), len(bed)) // window) * window
    if n == 0:
        return gains
    loud = np.abs(voices[:n]).reshape(-1, window).max(axis=1)
    under = np.abs(bed[:n]).reshape(-1, window).max(axis=1)
    speaking = loud > 1e-6
    each = np.ones(len(loud), dtype=np.float32)
    each[speaking] = np.clip(np.clip(target - under[speaking], 0.0, None) / loud[speaking], 0.35, 1.0)
    # each window takes the lowest of itself and its neighbours, so easing between them never goes above what is needed
    low = np.minimum(each, np.minimum(np.append(each[1:], each[-1]), np.insert(each[:-1], 0, each[0])))
    centres = np.arange(len(low)) * window + window // 2
    for begin in range(0, len(voices), 1 << 20):                 # a slice at a time: a long dub is large
        at = np.arange(begin, min(begin + (1 << 20), len(voices)))
        gains[at] = np.interp(at, centres, low)
    return gains


def _combined_peak(a: np.ndarray, b: np.ndarray, step: int = 1 << 20) -> float:
    """The loudest point of the two added together, found a slice at a time."""
    peak = 0.0
    for i in range(0, len(a), step):
        peak = max(peak, float(np.max(np.abs(a[i:i + step] + b[i:i + step]))))
    return peak


def build_track(placements: list[Placement], total_ms: int, sample_rate: int, regions: list[dict] | None = None):
    """The mixed dub: the voices over the original-sound bed."""
    voices, bed = build_stems(placements, total_ms, sample_rate, regions)
    return voices + bed


def apply_regions(bed: np.ndarray, regions: list[dict], sample_rate: int) -> np.ndarray:
    """Multiply the original-sound bed by each region's gain over that stretch of time."""
    out = bed.copy()
    for r in regions:
        a = max(0, int(sample_rate * r["start_ms"] / 1000))
        b = min(len(out), int(sample_rate * r["end_ms"] / 1000))
        if b > a:
            out[a:b] *= db_to_gain(float(r.get("db", 0.0)))
    return out


def peaks(data: np.ndarray, sample_rate: int, bins_per_second: int = BINS_PER_SECOND) -> list[float]:
    """Peak level (0 to 1) for each small slice of audio, for drawing a waveform."""
    if not data.size:
        return []
    per_bin = max(int(sample_rate / bins_per_second), 1)
    usable = (len(data) // per_bin) * per_bin
    if not usable:
        return [float(np.max(np.abs(data)))]
    grid = np.abs(data[:usable]).reshape(-1, per_bin).max(axis=1)
    top = float(grid.max()) or 1.0
    return [round(float(v) / top, 3) for v in grid]


def peaks_for_wav(path: str, bins_per_second: int = BINS_PER_SECOND) -> list[float]:
    data, sr = read_wav_mono(path)
    return peaks(data, sr, bins_per_second)
