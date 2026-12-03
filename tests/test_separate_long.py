"""A recording of any length is separated, a piece at a time, and the pieces join without a gap or a doubled stretch."""
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli.mixer import has_ffmpeg, write_wav_mono  # noqa: E402
from kauli.providers import separate  # noqa: E402


@pytest.mark.skipif(not has_ffmpeg(), reason="needs ffmpeg")
def test_a_long_recording_is_worked_through_in_pieces_and_comes_out_the_same_length(tmp_path, monkeypatch):
    monkeypatch.setattr(separate, "CHUNK_S", 2)
    monkeypatch.setattr(separate, "OVERLAP_S", 0.5)
    source = tmp_path / "long.wav"
    write_wav_mono(str(source), np.full(24000 * 7, 0.2, dtype=np.float32), 24000)            # seven seconds
    sizes = []

    def halves(stereo):
        sizes.append(stereo.shape[1] / separate.RATE)
        return stereo * 0.5, stereo * 0.25

    out = tmp_path / "v.wav", tmp_path / "b.wav"
    info = separate.split(str(source), str(out[0]), str(out[1]), runner=halves)
    assert len(sizes) == 4 and max(sizes) <= 2.5 and info["seconds"] == pytest.approx(7, abs=0.1)
    for path, level in zip(out, (0.1, 0.05), strict=True):
        with wave.open(str(path), "rb") as w:
            data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16) / 32767
        assert len(data) / separate.OUT_RATE == pytest.approx(7, abs=0.1)
        middle = data[2000:-2000]                                                           # clear of the very ends
        assert np.abs(middle - level).max() < 0.02                                          # even across the seams
    assert not [p for p in tmp_path.iterdir() if p.is_dir()]                                # nothing left behind
