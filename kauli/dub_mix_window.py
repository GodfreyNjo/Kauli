"""One stretch of the dub, mixed exactly as dub_mix.build_stems mixes the whole of it, so an edit in a long job only
remakes the seconds it touched instead of every minute of the recording.

The same sounds are laid in the same order, the background is read from the file only where it is needed, and the
two loudness rules come out the same:
  * with a separated background, the voices come down only near a loud moment; that is worked out in windows of
    WINDOW samples counted from the start of the recording, so a stretch is widened to whole windows with MARGIN
    windows either side, and only its middle is kept;
  * without one, voices and bed share one factor for the whole dub, taken from its loudest moment. The loudest moment
    of every block is kept (block_peaks), so a stretch knows whether the factor still holds; when it would change,
    the caller makes the whole dub again.
Sample offsets are in samples at the dub's rate throughout."""
from __future__ import annotations

import wave
from dataclasses import dataclass, field

import numpy as np

from . import dub_mix

WINDOW = 2048                 # the voice-gain window of dub_mix._voice_gain_beside, and the block of block_peaks
MARGIN = 3                    # whole windows either side whose gain depends on what lies beyond the stretch


def clip_samples(path: str, rate: int) -> int:
    """How many samples a clip will have once dub_mix.load has brought it to `rate`, read from its header only."""
    with wave.open(path, "rb") as w:
        frames, sr = w.getnframes(), w.getframerate()
    return frames if sr == rate else max(int(frames * rate / sr), 1)


def read_window(path: str, rate: int, a: int, b: int) -> np.ndarray:
    """Samples [a, b) of a wav file as dub_mix.load(path, rate) would give them, reading only what is needed."""
    out = np.zeros(max(0, b - a), dtype=np.float32)
    with wave.open(path, "rb") as w:
        sr, frames, channels = w.getframerate(), w.getnframes(), w.getnchannels()
        n = frames if sr == rate else max(int(frames * rate / sr), 1)
        b2 = min(b, n)
        if b2 <= a:
            return out
        if sr == rate:
            lo, hi = a, b2
        else:
            step = (frames - 1) / (n - 1) if n > 1 else 0.0
            idx = np.arange(a, b2, dtype=np.float64) * step
            if b2 == n and n > 1:
                idx[-1] = frames - 1
            lo, hi = int(np.floor(idx[0])), min(frames, int(np.ceil(idx[-1])) + 1)
        w.setpos(lo)
        raw = np.frombuffer(w.readframes(hi - lo), dtype=np.int16).astype(np.float32) / 32768.0
    if channels == 2:
        raw = raw.reshape(-1, 2).mean(axis=1)
    if sr == rate:
        out[: b2 - a] = raw
    else:
        out[: b2 - a] = np.interp(idx, np.arange(lo, lo + len(raw)), raw).astype(np.float32)
    return out


def widen(a: int, b: int, total: int) -> tuple[int, int]:
    """The stretch to mix so that [a, b) comes out exactly as in the whole dub: whole windows, with a margin. A change
    also moves the voices' gain up to two windows either side of it, so those are counted as changed too."""
    a, b = max(0, a - 2 * WINDOW), b + 2 * WINDOW
    lo = max(0, (a // WINDOW - MARGIN) * WINDOW)
    hi = (-(-b // WINDOW) + MARGIN) * WINDOW
    return lo, (total if hi >= total - WINDOW * (MARGIN + 1) else hi)


def _lay_window(track, data, start, stop, a, b) -> None:
    end = min(start + len(data), stop, a + len(track), b)
    lo = max(start, a)
    if end > lo:
        track[lo - a:end - a] += data[lo - start:end - start]


def _patch_window(bed, patches, rate, total, a) -> None:
    for start_ms, clip in patches:
        s = max(0, int(rate * start_ms / 1000))
        n = min(len(clip), total - s)
        if n <= 0:
            continue
        fade = min(int(rate * 0.02), n // 2)
        weight = np.ones(n, dtype=np.float32)
        if fade:
            weight[:fade] = np.linspace(0.0, 1.0, fade, dtype=np.float32)
            weight[-fade:] = weight[:fade][::-1]
        lo, hi = max(s, a), min(s + n, a + len(bed))
        if hi > lo:
            w = weight[lo - s:hi - s]
            bed[lo - a:hi - a] = bed[lo - a:hi - a] * (1.0 - w) + clip[lo - s:hi - s] * w


def _regions_window(bed, regions, rate, a) -> None:
    for r in regions:
        lo = max(a, max(0, int(rate * r["start_ms"] / 1000)))
        hi = min(a + len(bed), int(rate * r["end_ms"] / 1000))
        if hi > lo:
            bed[lo - a:hi - a] *= dub_mix.db_to_gain(float(r.get("db", 0.0)))


@dataclass
class Sounds:
    """What a dub is mixed from: the sounds and where they go, the background (a file, if separated), its repairs
    ((start_ms, file) pairs) and levels, and each clip's length in samples so clips far away are never opened."""
    placements: list
    total_ms: int
    rate: int
    regions: list = field(default_factory=list)
    underlay_path: str | None = None
    patches: list = field(default_factory=list)
    lengths: dict = field(default_factory=dict)


def raw_window(sounds: Sounds, a: int, b: int):
    """(voices, bed) for samples [a, b), before the loudness rules: the sounds laid, the background, its repairs and
    its levels."""
    placements, total_ms, rate, lengths = sounds.placements, sounds.total_ms, sounds.rate, sounds.lengths
    regions, underlay_path, patches = sounds.regions, sounds.underlay_path, sounds.patches
    total = int(rate * total_ms / 1000)
    voices = np.zeros(b - a, dtype=np.float32)
    bed = read_window(underlay_path, rate, a, b) if underlay_path else np.zeros(b - a, dtype=np.float32)
    for lane in dub_mix._lanes(placements).values():
        for i, p in enumerate(lane):
            start = int(rate * p.start_ms / 1000)
            nxt = lane[i + 1].start_ms if i + 1 < len(lane) else total_ms
            stop = min(total, int(rate * nxt / 1000))
            if start >= b or min(start + lengths[p.path], stop) <= a:
                continue
            data = dub_mix.load(p.path, rate) * dub_mix.db_to_gain(p.gain_db)
            if p.bed and underlay_path:
                lo, hi = max(start, a), min(start + len(data), stop, b)
                if hi > lo:
                    bed[lo - a:hi - a] = 0
            _lay_window(bed if p.bed else voices, data, start, stop, a, b)
    near = [(s, dub_mix.load(path, rate)) for s, path in patches or []
            if int(rate * s / 1000) < b and int(rate * s / 1000) + lengths[path] > a]
    _patch_window(bed, near, rate, total, a)
    _regions_window(bed, regions or [], rate, a)
    return voices, bed


def block_peaks(voices: np.ndarray, bed: np.ndarray) -> np.ndarray:
    """The loudest moment of voices and bed together in each block of WINDOW samples (the last block may be short)."""
    both = np.abs(voices + bed)
    n = (len(both) // WINDOW) * WINDOW
    full = both[:n].reshape(-1, WINDOW).max(axis=1) if n else np.zeros(0, dtype=np.float32)
    return np.append(full, both[n:].max()) if len(both) > n else full


def voice_gain(voices: np.ndarray, bed: np.ndarray) -> np.ndarray:
    return dub_mix._voice_gain_beside(voices, bed)


def write_into(path: str, data: np.ndarray, at: int) -> None:
    """Write samples over a mono 16-bit wav from sample `at`, leaving the rest of the file as it is."""
    pcm = (np.clip(data, -1.0, 1.0) * 32767).astype(np.int16)
    with open(path, "r+b") as fh:
        fh.seek(44 + at * 2)
        fh.write(pcm.tobytes())


def wav_peaks(path: str, rate: int, first_bin: int, last_bin: int, per_bin: int) -> list[float]:
    """The raw (not scaled) peak of bins [first_bin, last_bin) of a wav, as dub_mix.peaks measures them."""
    data = read_window(path, rate, first_bin * per_bin, last_bin * per_bin)
    usable = (len(data) // per_bin) * per_bin
    return [round(float(v), 4) for v in np.abs(data[:usable]).reshape(-1, per_bin).max(axis=1)] if usable else []
