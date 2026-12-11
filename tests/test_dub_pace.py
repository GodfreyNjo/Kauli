"""Every dubbed line keeps the original speaker's pace: it takes as long as they took to say it."""
import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import dub, _staff  # noqa: E402,F401
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from kauli import dub_ops, pipeline, timing  # noqa: E402
from kauli.mixer import read_wav_mono, write_wav_mono  # noqa: E402
from kauli.models import Job, Segment  # noqa: E402
from webapp import kedapp_api, kedapp_render  # noqa: E402


def _line(start=0, end=2000, budget=None, **kw):
    return Segment(segment_id="x", index=0, start_ms=start, end_ms=end, edited_text="hola",
                   budget_ms=budget or end - start, **kw)


def test_the_target_is_how_long_the_speaker_took_unless_an_editor_set_the_window():
    assert timing.pace_target_ms(_line(0, 2000, budget=3500)) == 2000      # not the silence after them
    assert timing.pace_target_ms(_line(0, 2000, dub_start_ms=0, dub_end_ms=2600)) == 2600


def test_a_voice_never_goes_past_what_still_sounds_like_speech():
    assert timing.paced_goal_ms(1000, 1100) == 1100
    assert timing.paced_goal_ms(1000, 3000) == 1250                       # slowed by 25% at most
    assert timing.paced_goal_ms(2000, 1000) == 1500                       # sped up by 25% at most


def _fake_stretch(monkeypatch):
    seen = []

    def stretch(src, dst, factor):
        seen.append(factor)
        Path(dst).write_bytes(b"x")
        return True
    monkeypatch.setattr(pipeline, "time_stretch", stretch)
    return seen


def test_a_short_translation_is_not_slowed_to_fill_the_pause_after_the_speaker(monkeypatch, tmp_path):
    seen = _fake_stretch(monkeypatch)
    seg = _line(0, 2000, budget=3500)
    path, ms = pipeline.apply_stretch_fit(seg, tmp_path / "x.wav", 1900, tmp_path)
    assert ms == 2000 and seen == [1900 / 2000] and not seg.review_flag
    seg = _line(0, 2000, budget=3500)
    _path, ms = pipeline.apply_stretch_fit(seg, tmp_path / "x.wav", 2300, tmp_path)   # a long one is quickened
    assert ms == 2000 and "emergency_stretch_applied" in seg.review_reasons


def test_a_line_already_at_the_pace_is_left_alone(monkeypatch, tmp_path):
    seen = _fake_stretch(monkeypatch)
    raw = tmp_path / "x.wav"
    assert pipeline.apply_stretch_fit(_line(), raw, 2010, tmp_path) == (raw, 2010) and not seen


def test_the_rate_beside_a_line_is_against_the_speakers_pace():
    seg = _line(0, 2000, budget=4000, natural_ms=2000)
    assert dub_ops.speech_rate(seg) == 1.0


def test_a_dub_voiced_before_the_pace_rule_is_fitted_again_without_speaking_again(env, dub):
    job = Job.load(str(Path(dub["outdir"]) / "manifest.json"))
    seg = job.segments[0]
    raw = sorted(Path(seg.audio_path).parent.glob("s0_v*_raw.wav"))[-1]
    data, sr = read_wav_mono(str(raw))
    old = Path(seg.audio_path).with_name("s0_vold000_fit.wav")              # the old rule: dragged to fill 1.6x
    write_wav_mono(str(old), np.repeat(data, 2)[: int(len(data) * 1.6)], sr)
    later = time.time() + 5
    os.utime(old, (later, later))
    seg.audio_path, seg.rendered_duration_ms = str(old), int(len(data) * 1.6 / sr * 1000)
    job.save(str(Path(dub["outdir"]) / "manifest.json"))

    assert kedapp_render.match_pace(dub, job) == 1
    goal = timing.paced_goal_ms(int(len(data) / sr * 1000), timing.pace_target_ms(seg))
    assert abs(seg.rendered_duration_ms - goal) <= 30 and seg.natural_ms == int(len(data) / sr * 1000)
    assert kedapp_render.match_pace(dub, job) == 0                          # done once, then left alone


def test_opening_the_editor_fits_an_old_dub_once(env, dub, monkeypatch):
    _staff(env)
    calls = []
    monkeypatch.setattr(kedapp_render, "match_pace", lambda order, job: calls.append(order["id"]) or 0)
    started = []
    monkeypatch.setattr(kedapp_api.threading, "Thread", lambda target, daemon: started.append(target) or
                        type("T", (), {"start": staticmethod(target)})())
    env.client.get(f"/staff/kedapp/{dub['id']}/api/state")
    env.client.get(f"/staff/kedapp/{dub['id']}/api/state")
    assert calls == [dub["id"]] and (Path(dub["outdir"]) / kedapp_api.PACE_MARK).exists()
