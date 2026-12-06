"""The dubbing editor's mix is remade only where an edit changed it, and what it writes is the same, sample for sample,
as making the whole dub again: with and without a separated background, for a move, a volume change, a deleted line,
a background level and a repaired stretch. Anything it cannot account for makes the whole mix again."""
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli import dub_mix  # noqa: E402
from kauli.mixer import read_wav_mono, write_wav_mono  # noqa: E402
from webapp import kedapp_mixcache as mc  # noqa: E402

RATE = 8000
TOTAL_MS = 180_000


def _tone(path: Path, seconds: float, freq: float, level: float = 0.3, rate: int = RATE) -> str:
    t = np.arange(int(rate * seconds)) / rate
    write_wav_mono(str(path), (np.sin(2 * np.pi * freq * t) * level).astype(np.float32), rate)
    return str(path)


def _setup(tmp_path: Path, background: bool):
    out = tmp_path / "job"
    out.mkdir()
    clips = [_tone(tmp_path / f"line{i}.wav", 2.5 + i * 0.4, 180 + 40 * i, 0.2 + 0.05 * i) for i in range(8)]
    paths = {"mix": out / "dub.wav", "voices": out / "voices.wav", "bed": out / "bed.wav",
             "background": out / "background.wav"}
    if background:                                        # a background at another rate, to test reading a stretch
        noise = np.random.default_rng(3).normal(0, 0.15, int(11025 * TOTAL_MS / 1000)).astype(np.float32)
        write_wav_mono(str(paths["background"]), noise, 11025)
    placements = [dub_mix.Placement(2000 + i * 6500, c, f"S{i % 2}", 0.0) for i, c in enumerate(clips)]
    placements.append(dub_mix.Placement(30_000, _tone(tmp_path / "orig.wav", 3, 90, 0.05), None, 0.0, bed=True))
    return out, paths, placements


def _whole(tmp_path: Path, paths, placements, regions, cleaned) -> dict:
    """The same dub made whole in a fresh folder, for comparison."""
    fresh = tmp_path / "fresh"
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir()
    other = {k: fresh / v.name for k, v in paths.items() if k != "background"}
    other["background"] = paths["background"]
    assert mc.remix(str(fresh), other, RATE, TOTAL_MS, placements, regions, cleaned) is None
    return {k: read_wav_mono(str(other[k]))[0] for k in mc.TRACKS}


def _same(paths, expected) -> None:
    for track in mc.TRACKS:
        got = read_wav_mono(str(paths[track]))[0]
        assert len(got) == len(expected[track])
        assert np.max(np.abs(got - expected[track])) <= 1.5 / 32768, track      # at most one step of 16-bit sound


@pytest.mark.parametrize("background", [False, True])
def test_an_edit_remakes_only_its_stretch_and_matches_a_whole_mix(tmp_path, background):
    out, paths, placements = _setup(tmp_path, background)
    regions, cleaned = [], []
    assert mc.remix(str(out), paths, RATE, TOTAL_MS, placements, regions, cleaned) is None     # the first is whole
    mc.load_peaks(out, "voices", paths["voices"], 20)

    placements[3] = dub_mix.Placement(placements[3].start_ms + 700, placements[3].path, "S1", -4.0)   # move, quieter
    del placements[5]                                                                                # a deleted line
    regions = [{"start_ms": 29_000, "end_ms": 34_000, "db": -8.0}]                                   # background level
    fix = _tone(tmp_path / "clean.wav", 1.5, 60, 0.1)
    cleaned = [{"start_ms": 60_000, "path": fix}]                                                   # a repaired stretch
    made = mc.remix(str(out), paths, RATE, TOTAL_MS, placements, regions, cleaned)
    assert made and sum(b - a for a, b in made) < TOTAL_MS * 0.6 and all(b > a for a, b in made)
    _same(paths, _whole(tmp_path, paths, placements, regions, cleaned))

    peaks = mc.load_peaks(out, "voices", paths["voices"], 20)          # the kept waveform was corrected, not remade
    raw, _sr = mc.raw_peaks(paths["voices"], 20)
    assert peaks["raw"] == raw
    assert mc.remix(str(out), paths, RATE, TOTAL_MS, placements, regions, cleaned) == []     # nothing changed


def test_whatever_it_cannot_account_for_makes_the_whole_mix(tmp_path, monkeypatch):
    monkeypatch.setattr(mc, "WHOLE_SHARE", 0.1)
    out, paths, placements = _setup(tmp_path, False)
    assert mc.remix(str(out), paths, RATE, TOTAL_MS, placements, [], []) is None
    write_wav_mono(str(paths["voices"]), np.zeros(10, dtype=np.float32), RATE)          # changed by something else
    assert mc.remix(str(out), paths, RATE, TOTAL_MS, placements, [], []) is None
    loud = dub_mix.Placement(30_000, _tone(tmp_path / "loud.wav", 2, 300, 0.95), "S9", 0.0)
    assert mc.remix(str(out), paths, RATE, TOTAL_MS, placements + [loud], [], []) is None    # the loudest moment moved
    _same(paths, _whole(tmp_path, paths, placements + [loud], [], []))
    shifted = [dub_mix.Placement(p.start_ms + 300, p.path, p.speaker, p.gain_db, p.bed) for p in placements]
    assert mc.remix(str(out), paths, RATE, TOTAL_MS, shifted + [loud], [], []) is None       # most of the dub moved
