"""Keeps the dubbing editor's mix up to date without making the whole of it again after every edit.

A full mix of a long dub takes seconds (a 36-minute job: about 5.5 s, writing three 90 MB files), and the editor waited
for it after every move, merge, delete, volume change and undo. Now the mix remembers what it was made from (where
every sound sat, the background levels and repairs, the files it wrote). After an edit only the stretches whose
sounds changed are mixed again (kauli.dub_mix_window), written over the same files in place, and the waveforms the
editor draws are corrected for those stretches only. Anything it cannot account for (no record yet, a file changed by
something else, a new background, an edit across much of the dub, or a loudest moment that moved) makes the whole mix
again, exactly as before.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

from kauli import dub_mix
from kauli import dub_mix_window as win
from kauli.mixer import write_wav_mono

STATE = "kedapp_mix.json"
BLOCKS = "kedapp_mix_blocks.npy"
WHOLE_SHARE = 0.35            # an edit touching more than this share of the dub makes the whole mix again
TRACKS = ("mix", "voices", "bed")


def _file_sig(path: Path) -> list | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size]


def describe(placements, total_ms: int) -> list[list]:
    """Each sound as [start_ms, file, speaker, gain, bed, stop_ms]: stop_ms is where the same lane's next sound starts,
    which cuts it, so a change to a neighbour shows as a change here too."""
    out = []
    for lane in dub_mix._lanes(placements).values():
        for i, p in enumerate(lane):
            stop = lane[i + 1].start_ms if i + 1 < len(lane) else total_ms
            out.append([int(p.start_ms), p.path, p.speaker, round(float(p.gain_db), 3), bool(p.bed), int(stop)])
    return out


class Mix:
    """Everything one remix needs: the order's files, the sounds and the levels."""

    def __init__(self, outdir: str, paths: dict, rate: int, total_ms: int, placements, regions, cleaned):
        self.outdir, self.paths, self.rate, self.total_ms = Path(outdir), paths, rate, int(total_ms)
        self.total = int(rate * total_ms / 1000)
        self.placements, self.regions = placements, [dict(r) for r in regions or []]
        self.cleaned = [(int(c["start_ms"]), c["path"]) for c in cleaned if Path(c["path"]).exists()]
        bg = paths["background"]
        self.underlay = str(bg) if bg.exists() else None

    # ---------------------------------------------------------------- the record of what the mix was made from
    def lengths(self, old: dict) -> dict:
        known = dict(old.get("lengths") or {})
        for path in {p.path for p in self.placements} | {c[1] for c in self.cleaned}:
            if path not in known:
                known[path] = win.clip_samples(path, self.rate)
        return known

    def record(self, lengths: dict, peak: float | None) -> dict:
        return {"v": 1, "rate": self.rate, "total": self.total, "total_ms": self.total_ms,
                "underlay": _file_sig(Path(self.underlay)) if self.underlay else None,
                "files": {t: _file_sig(self.paths[t]) for t in TRACKS},
                "placements": describe(self.placements, self.total_ms),
                "lengths": {p: lengths[p] for p in {p.path for p in self.placements} | {c[1] for c in self.cleaned}},
                "regions": [[r["start_ms"], r["end_ms"], float(r.get("db", 0.0))] for r in self.regions],
                "cleaned": [list(c) for c in self.cleaned], "peak": peak}

    def load_state(self) -> dict:
        try:
            return json.loads((self.outdir / STATE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def save_state(self, state: dict) -> None:
        tmp = self.outdir / (STATE + ".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, self.outdir / STATE)

    def still_valid(self, old: dict) -> bool:
        """The files are the ones this record describes, at this rate and length, over the same background."""
        return bool(old) and old.get("v") == 1 and old.get("rate") == self.rate and old.get("total") == self.total \
            and old.get("underlay") == (_file_sig(Path(self.underlay)) if self.underlay else None) \
            and all(old.get("files", {}).get(t) == _file_sig(self.paths[t]) for t in TRACKS) \
            and (self.underlay or (self.outdir / BLOCKS).exists())

    # ---------------------------------------------------------------- what changed
    def changed(self, old: dict, lengths: dict) -> list[tuple[int, int]]:
        """The stretches (in samples) whose sound differs from what the record says was mixed."""
        spans = []
        before = {tuple(s) for s in old["placements"]}
        now = {tuple(s) for s in describe(self.placements, self.total_ms)}
        for start_ms, path, _sp, _g, _bed, stop_ms in before ^ now:
            a, stop = int(self.rate * start_ms / 1000), int(self.rate * stop_ms / 1000)
            spans.append((a, min(a + int(lengths.get(path) or stop - a), stop, self.total)))
        regions_now = {(r["start_ms"], r["end_ms"], float(r.get("db", 0.0))) for r in self.regions}
        for start_ms, end_ms, _db in {tuple(r) for r in old["regions"]} ^ regions_now:
            spans.append((int(self.rate * start_ms / 1000), int(self.rate * end_ms / 1000)))
        for start_ms, path in {tuple(c) for c in old["cleaned"]} ^ set(self.cleaned):
            a = int(self.rate * start_ms / 1000)
            spans.append((a, a + int(lengths.get(path) or self.total - a)))
        return merge_spans([(max(0, a), min(b, self.total)) for a, b in spans if b > a])

    # ---------------------------------------------------------------- making it
    def full(self, lengths: dict) -> None:
        rate = self.rate
        underlay = dub_mix.load(self.underlay, rate) if self.underlay else None
        cleaned = [(s, dub_mix.load(p, rate)) for s, p in self.cleaned]
        info: dict = {}
        voices, bed = dub_mix.build_stems(self.placements, self.total_ms, rate, self.regions, underlay, cleaned, info)
        peak = None
        if underlay is None:              # the factor build_stems used: kept so a later stretch can use the same one
            peak = float(info.get("peak") or 0.0)
            scale = peak / (10 ** (-3.0 / 20)) if peak > 0 else 1.0           # undo the factor: blocks are kept raw
            np.save(self.outdir / BLOCKS, (win.block_peaks(voices, bed) * scale).astype(np.float32))
        write_wav_mono(str(self.paths["mix"]), voices + bed, rate)
        write_wav_mono(str(self.paths["voices"]), voices, rate)
        write_wav_mono(str(self.paths["bed"]), bed, rate)
        self.save_state(self.record(lengths, peak))

    def patch(self, old: dict, spans, lengths: dict) -> list[tuple[int, int]] | None:
        """Mix each changed stretch and write it in place. None when only a whole mix can be right."""
        made, blocks = [], None if self.underlay else np.load(self.outdir / BLOCKS)
        for a, b in spans:
            lo, hi = win.widen(a, b, self.total)
            voices, bed = win.raw_window(win.Sounds(self.placements, self.total_ms, self.rate, self.regions,
                                                    self.underlay, self.cleaned, lengths), lo, hi)
            if blocks is not None:
                fresh = win.block_peaks(voices, bed)
                blocks[lo // win.WINDOW: lo // win.WINDOW + len(fresh)] = fresh
            made.append((lo, hi, voices, bed))
        peak = None
        if blocks is not None:
            peak, was = float(blocks.max()) if len(blocks) else 0.0, float(old.get("peak") or 0.0)
            if abs(peak - was) > 1e-5 * max(was, 1e-6):
                return None                                   # the loudest moment moved: every sample's level changes
            peak = was
        written = [self._write(lo, hi, voices, bed, peak) for lo, hi, voices, bed in made]
        if blocks is not None:
            np.save(self.outdir / BLOCKS, blocks)
        self.save_state(self.record(lengths, peak))
        return written

    def _write(self, lo, hi, voices, bed, peak) -> tuple[int, int]:
        if peak is None:
            voices = voices * win.voice_gain(voices, bed)
        else:
            factor = (10 ** (-3.0 / 20)) / peak if peak > 0 else 1.0
            voices, bed = voices * factor, bed * factor
        keep_a = lo if lo == 0 else lo + win.MARGIN * win.WINDOW
        keep_b = hi if hi == self.total else hi - win.MARGIN * win.WINDOW
        i, j = keep_a - lo, keep_b - lo
        for track, data in (("mix", voices[i:j] + bed[i:j]), ("voices", voices[i:j]), ("bed", bed[i:j])):
            win.write_into(str(self.paths[track]), data, keep_a)
        return keep_a, keep_b


def merge_spans(spans: list[tuple[int, int]], join: int = win.WINDOW * 8) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + join:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def remix(outdir: str, paths: dict, rate: int, total_ms: int, placements, regions, cleaned) -> list | None:
    """Bring the mix and the two stems up to date. Returns the stretches remade as [start_ms, end_ms] pairs, or None
    when the whole mix was made again."""
    mix = Mix(outdir, paths, rate, total_ms, placements, regions, cleaned)
    old = mix.load_state()
    lengths = mix.lengths(old)
    written = None
    if mix.still_valid(old):
        spans = mix.changed(old, lengths)
        if not spans:
            return []
        if sum(b - a for a, b in spans) <= WHOLE_SHARE * mix.total:
            before = {t: old["files"][t] for t in ("voices", "bed")}
            written = mix.patch(old, spans, lengths)
            if written is not None:
                for track in ("voices", "bed"):
                    patch_peaks(Path(outdir), track, paths[track], rate, written, before[track])
    if written is None:
        mix.full(lengths)
        return None
    return [[round(a * 1000 / rate), round(b * 1000 / rate)] for a, b in written]


# -------------------------------------------------------------------- waveforms
def peaks_file(outdir: Path, track: str, bps: int) -> Path:
    return outdir / f"kedapp_peaks_{track}_{bps}.json"


def raw_peaks(path: Path, bps: int) -> tuple[list[float], int]:
    """The loudest moment of each 1/bps second of a wav (not scaled), and the file's rate."""
    data, sr = dub_mix.read_wav_mono(str(path))
    per = max(int(sr / bps), 1)
    usable = (len(data) // per) * per
    grid = np.abs(data[:usable]).reshape(-1, per).max(axis=1) if usable else np.zeros(0)
    return [round(float(v), 4) for v in grid], sr


def load_peaks(outdir: Path, track: str, file: Path, bps: int) -> dict:
    """The waveform of a track, worked out once per version of its file and kept beside the job."""
    cache, sig = peaks_file(outdir, track, bps), _file_sig(file)
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("sig") == sig:
            return data
    except (OSError, ValueError):
        pass
    raw, _sr = raw_peaks(file, bps)
    data = {"bps": bps, "raw": raw, "top": max(raw, default=0.0) or 1.0, "sig": sig}
    cache.write_text(json.dumps(data), encoding="utf-8")
    return data


def patch_peaks(outdir: Path, track: str, file: Path, rate: int, written, old_sig) -> None:
    """Correct a kept waveform for the stretches just written, when it described the file as it was before."""
    for cache in outdir.glob(f"kedapp_peaks_{track}_*.json"):
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("sig") != old_sig or "raw" not in data:
            cache.unlink(missing_ok=True)
            continue
        per, raw = max(int(rate / data["bps"]), 1), data["raw"]
        for a, b in written:
            first, last = a // per, min(-(-b // per), len(raw))
            if last > first:
                raw[first:last] = win.wav_peaks(str(file), rate, first, last, per)
        data.update(raw=raw, top=max(raw, default=0.0) or 1.0, sig=_file_sig(file))
        cache.write_text(json.dumps(data), encoding="utf-8")
