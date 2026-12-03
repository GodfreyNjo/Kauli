"""Speech that can still be heard in a stretch of the background is removed from just that stretch, and Undo works."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli import dub_mix, dub_ops  # noqa: E402
from kauli.models import Job  # noqa: E402
from kauli.mixer import write_wav_mono  # noqa: E402
from kauli.providers import separate  # noqa: E402
from test_kedapp import dub, env, wav_bytes, _api, _staff  # noqa: E402,F401


def test_a_cleaned_stretch_replaces_the_bed_there_and_only_there():
    bed = np.full(16000, 0.5, dtype=np.float32)
    dub_mix.apply_patches(bed, [(250, np.zeros(8000, dtype=np.float32))], 16000)
    assert bed[3000] == 0.5 and abs(bed[8000]) < 1e-6 and bed[-1] == 0.5          # 250 ms to 750 ms is the new sound


def test_a_later_cleaning_replaces_the_one_it_overlaps():
    job = Job.__new__(Job)
    job.bg_clean = []
    for a, b in ((1000, 3000), (5000, 6000), (2500, 4000)):
        dub_ops.set_cleaned(job, a, b, f"{a}.wav")
    assert [(c["start_ms"], c["end_ms"]) for c in job.bg_clean] == [(2500, 4000), (5000, 6000)]


def test_the_editor_cleans_a_picked_stretch_remembers_it_and_can_undo(env, dub, monkeypatch):
    _staff(env)
    asked = []

    def fake_clean(src, start_ms, end_ms, out_path, runner=None):
        asked.append((start_ms, end_ms))
        write_wav_mono(out_path, np.zeros(int(24000 * (end_ms - start_ms) / 1000), dtype=np.float32), 24000)
    monkeypatch.setattr(separate, "clean_window", fake_clean)
    done = _api(env, dub, "background/clean", {"start_ms": 0, "end_ms": 600}).json()
    assert asked == [(0, 600)] and done["bg_clean"] == [{"start_ms": 0, "end_ms": 600}]
    saved = Job.load(str(Path(dub["outdir"]) / "manifest.json"))
    assert Path(saved.bg_clean[0]["path"]).exists()
    assert _api(env, dub, "undo").json()["bg_clean"] == []


def test_too_much_or_too_little_is_refused_in_plain_words(env, dub):
    _staff(env)
    url = f"/staff/kedapp/{dub['id']}/api/background/clean"
    little = env.client.post(url, json={"start_ms": 0, "end_ms": 50})
    assert little.status_code == 400 and "fifth of a second" in little.json()["error"]
    off = env.client.post(url, json={"start_ms": 0, "end_ms": 900})
    assert off.status_code == 400 and "not switched on" in off.json()["error"]
