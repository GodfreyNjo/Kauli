"""The dubbing workstation's core rules: the tag markup, the line operations, the review levels and the mixer."""
import json
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli import dub_levels, dub_markup, dub_mix, dub_ops  # noqa: E402
from kauli.models import Job, Segment  # noqa: E402


def _seg(i, start, end, text, speaker="A", **kw):
    return Segment(segment_id=f"s{i}", index=i, start_ms=start, end_ms=end, speaker_id=speaker, edited_text=text,
                   source_transcript=f"source {i}", budget_ms=end - start, audio_path=f"/a{i}.wav", **kw)


def _job():
    return Job(source_duration_ms=20000, segments=[
        _seg(0, 0, 3000, "Hello there."), _seg(1, 3500, 6000, "How are you?"),
        _seg(2, 7000, 9000, "Fine.", speaker="B")])


# ------------------------------------------------------------------ markup
def test_pause_and_pronunciation_tags_are_planned_and_hidden_from_the_written_line():
    text = "Oui. <pause /> Euh {p:0.5} je vais {v:Mesa Verde|may-sa vair-dey} bien."
    plan = dub_markup.plan(text)
    assert [c for c, _ in plan.chunks] == ["Oui.", "Euh", "je vais may-sa vair-dey bien."]
    assert [ms for _, ms in plan.chunks] == [600, 500, 0]
    assert dub_markup.written_text(text) == "Oui. Euh je vais Mesa Verde bien."
    assert dub_markup.spoken_text("{v:ADA|A-D-A} rules") == "A-D-A rules"


def test_break_time_variants_and_unknown_pauses():
    assert dub_markup.plan("a <break time /> b").chunks == [("a", 300), ("b", 0)]
    assert dub_markup.plan('a <break time="0.8s" /> b').chunks[0] == ("a", 800)
    assert dub_markup.plan('a <break time="250ms" /> b').chunks[0] == ("a", 250)
    assert dub_markup.plan("a {p:nope} b").problems


def test_emotion_tags_are_for_premium_and_only_acted_by_voices_that_can():
    assert "only for Premium" in dub_markup.plan("{e:soft} hi", "elevenlabs", emotions_allowed=False).problems[0]
    assert "cannot act" in dub_markup.plan("{e:soft} hi", "piper").problems[0]
    acted = dub_markup.plan("Oh no {e:scared} please stop", "elevenlabs")
    assert acted.emotions == ["scared"] and acted.chunks == [("Oh no [scared] please stop", 0)]
    assert dub_markup.plan("{e:soft} hi", "piper").chunks == [("hi", 0)]           # never read aloud


def test_validation_finds_broken_tags_and_insert_keeps_spacing():
    assert dub_markup.validate("fine {v:ADA|A-D-A}") == []
    assert dub_markup.validate("broken {v:ADA") and dub_markup.validate("{v:|x}")
    assert dub_markup.insert_tag("Hello world", "<pause />", 5) == "Hello <pause /> world"


# --------------------------------------------------------------------- ops
def test_setting_text_or_the_window_marks_the_audio_stale_and_fits_to_the_window():
    job = _job()
    dub_ops.set_text(job, "s0", "Hi.")
    assert job.segments[0].audio_stale and job.segments[0].final_text == "Hi."
    dub_ops.set_window(job, "s0", 500, 3400)
    seg = job.segments[0]
    assert (seg.slot_start_ms, seg.slot_end_ms, seg.budget_ms) == (500, 3400, 2900)
    with pytest.raises(dub_ops.OpError):
        dub_ops.set_window(job, "s0", 1000, 1050)


def test_merging_joins_text_and_window_and_only_for_the_same_speaker():
    job = _job()
    dub_ops.merge_with_next(job, "s0")
    first = job.segments[0]
    assert first.final_text == "Hello there. How are you?" and (first.slot_start_ms, first.slot_end_ms) == (0, 6000)
    assert first.audio_path is None and [flag["code"] for flag in dub_ops.flags(first)] == ["missing_audio"]
    assert len(job.segments) == 2
    with pytest.raises(dub_ops.OpError, match="different speaker"):
        dub_ops.merge_with_next(job, "s0")
    dub_ops.merge_with_previous(_job(), "s1")


def test_splitting_shares_text_window_and_source_in_proportion():
    job = _job()
    dub_ops.split_at(job, "s0", len("Hello"))
    a, b = job.segments[0], job.segments[1]
    assert (a.final_text, b.final_text) == ("Hello", "there.")
    assert a.slot_end_ms == b.slot_start_ms and a.slot_start_ms == 0 and b.slot_end_ms == 3000
    assert a.audio_path is None and b.audio_path is None
    with pytest.raises(dub_ops.OpError):
        dub_ops.split_at(job, "s0", 0)


def test_retaining_the_original_and_adding_a_retained_stretch():
    job = _job()
    dub_ops.retain_original(job, "s1")
    assert job.segments[1].retain_original and not dub_ops.flags(job.segments[1])
    added = dub_ops.add_retained(job, 10000, 12000)
    assert job.segments[-1].segment_id == added[0] and job.segments[-1].retain_original
    dub_ops.delete_segment(job, added[0])
    assert all(s.segment_id != added[0] for s in job.segments)


def test_new_lines_nudging_and_background_regions():
    job = _job()
    new = dub_ops.create_beside(job, "s2", below=True)[0]
    assert dub_ops.find(job, new)[1].slot_start_ms == 9000
    dub_ops.nudge(job, "s2", 200)
    assert dub_ops.find(job, "s2")[1].slot_start_ms == 7200
    dub_ops.set_background(job, 1000, 5000, -12)
    dub_ops.set_background(job, 3000, 7000, -6)
    assert [(r["start_ms"], r["end_ms"], r["db"]) for r in job.bg_regions] == [(1000, 3000, -12.0), (3000, 7000, -6.0)]


def test_speech_rate_flags_and_find_replace():
    seg = _seg(0, 0, 2000, "x")
    seg.natural_ms, seg.audio_stale = 2860, False
    assert dub_ops.speech_rate(seg) == 1.43 and dub_ops.flags(seg)[0]["code"] == "too_fast"
    seg.natural_ms = 1000
    assert dub_ops.flags(seg)[0]["code"] == "too_short"
    job = _job()
    job.segments[0].edited_text = "Anna and anna"
    assert dub_ops.find_matches(job, "anna") == [{"segment_id": "s0", "count": 2}]
    assert dub_ops.find_matches(job, "anna", case=True) == [{"segment_id": "s0", "count": 1}]
    assert dub_ops.replace_in(job, "Anna", "{v:Anna|onna}", case=True) == ["s0"]
    assert job.segments[0].final_text == "{v:Anna|onna} and anna" and job.segments[0].audio_stale
    assert job.segments[0].written_text == "Anna and anna"


def test_a_job_with_the_new_fields_saves_and_an_old_manifest_still_loads(tmp_path):
    job = _job()
    job.dub_review_level = "premium"
    dub_ops.set_background(job, 0, 1000, -3)
    path = tmp_path / "manifest.json"
    job.save(str(path))
    again = Job.load(str(path))
    assert again.dub_review_level == "premium" and again.bg_regions[0]["db"] == -3.0
    assert again.segments[0].audio_stale is False
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("dub_review_level", "bg_regions"):
        del data[key]
    for seg in data["segments"]:
        for key in ("dub_start_ms", "dub_end_ms", "natural_ms", "retain_original", "volume_db", "audio_stale"):
            del seg[key]
    path.write_text(json.dumps(data), encoding="utf-8")
    old = Job.load(str(path))                                          # a manifest made before the workstation existed
    assert old.dub_review_level == "standard" and old.bg_regions == [] and old.segments[0].dub_start_ms is None


# ------------------------------------------------------------------ levels
def test_review_levels_decide_the_tools_and_default_to_standard():
    assert dub_levels.normalise("PREMIUM") == "premium" and dub_levels.normalise("nonsense") == "standard"
    assert dub_levels.allows("premium", "emotion") and not dub_levels.allows("standard", "emotion")
    assert dub_levels.allows("light", "speech_rate") and dub_levels.allows("standard", "lip_sync")
    assert dub_levels.level_for_order("studio") == "premium" and dub_levels.level_for_order("human") == "standard"
    assert set(dub_levels.CHECKLISTS) == set(dub_levels.LEVELS)


# --------------------------------------------------------------------- mix
def _wav(path, seconds, level, sr=8000):
    data = (np.ones(int(sr * seconds)) * level * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())


def test_speakers_overlap_each_other_but_never_themselves(tmp_path):
    for name, secs, level in (("a1", 2, 0.2), ("a2", 1, 0.2), ("b1", 1, 0.2)):
        _wav(tmp_path / f"{name}.wav", secs, level)
    track = dub_mix.build_track([
        dub_mix.Placement(0, str(tmp_path / "a1.wav"), "A"), dub_mix.Placement(1000, str(tmp_path / "a2.wav"), "A"),
        dub_mix.Placement(500, str(tmp_path / "b1.wav"), "B")], 3000, 8000)
    at = lambda ms: abs(float(track[int(8 * ms)]))                                               # noqa: E731
    assert at(700) > at(100) * 1.5                      # B talks over A: the two add up
    assert at(1500) < at(700)                           # A's first line was cut where A's next line starts, not stacked


def test_the_background_is_levelled_by_region_and_peaks_are_drawn(tmp_path):
    _wav(tmp_path / "bed.wav", 2, 0.5)
    quiet = dub_mix.build_track([dub_mix.Placement(0, str(tmp_path / "bed.wav"), None, bed=True)], 2000, 8000,
                                regions=[{"start_ms": 0, "end_ms": 1000, "db": -20.0}])
    assert abs(float(quiet[12000])) > abs(float(quiet[4000])) * 5          # the second second was not turned down
    assert dub_mix.db_to_gain(-6) == pytest.approx(0.501, abs=0.01)
    bars = dub_mix.peaks(np.sin(np.linspace(0, 200, 16000)).astype(np.float32), 8000)
    assert len(bars) == 2 * dub_mix.BINS_PER_SECOND and max(bars) == 1.0


def test_a_name_typed_before_the_words_is_shown_as_the_speaker_and_kept_out_of_the_text_box():
    from webapp import kedapp_state
    job = Job(source_duration_ms=20000, segments=[
        Segment(segment_id="s0", index=0, start_ms=0, end_ms=3000, speaker_id="SPK_1",
                edited_text="RIGATHI GACHAGUA: Karibu nyote.", source_transcript="RIGATHI GACHAGUA: Welcome all.",
                budget_ms=3000, audio_path="/a0.wav"),
        Segment(segment_id="s1", index=1, start_ms=3500, end_ms=6000, speaker_id="SPK_1", edited_text="Asanteni sana.",
                source_transcript="Thank you very much.", budget_ms=2500, audio_path="/a1.wav"),
        Segment(segment_id="s2", index=2, start_ms=7000, end_ms=9000, speaker_id="SPK_2", edited_text="Sawa.",
                source_transcript="Okay.", budget_ms=2000, audio_path="/a2.wav")])
    shown = {s["id"]: s for s in kedapp_state.segments(job)}
    assert shown["s0"]["speaker_name"] == "RIGATHI GACHAGUA" and shown["s0"]["speaker"] == "SPK_1"
    assert shown["s0"]["text"] == "Karibu nyote." and shown["s0"]["source_text"] == "Welcome all."
    assert shown["s1"]["speaker_name"] == "RIGATHI GACHAGUA"        # the label carries the name on its other lines
    assert shown["s2"]["speaker_name"] == "" and shown["s2"]["text"] == "Sawa."     # nobody named SPK_2


def test_saving_the_words_puts_the_name_back_so_captions_keep_it_but_the_voice_never_reads_it():
    job = Job(source_duration_ms=20000, segments=[
        Segment(segment_id="s0", index=0, start_ms=0, end_ms=3000, speaker_id="SPK_1",
                edited_text="RIGATHI GACHAGUA: Karibu.", source_transcript="x", budget_ms=3000, audio_path="/a0.wav")])
    dub_ops.set_text(job, "s0", "Karibuni nyote.")
    assert job.segments[0].final_text == "RIGATHI GACHAGUA: Karibuni nyote."
    dub_ops.set_text(job, "s0", "ABEL: Hapana.")                    # a name the editor typed themselves wins
    assert job.segments[0].final_text == "ABEL: Hapana."


def test_a_sentence_that_ends_in_a_colon_is_not_taken_for_a_speaker_name():
    from kauli.models import split_off_name_tag
    from webapp import kedapp_state
    assert split_off_name_tag("RIGATHI GACHAGUA: Karibu.") == ("RIGATHI GACHAGUA:", "Karibu.")
    assert split_off_name_tag("Dr. Amara Okafor: Hello.")[0] == "Dr. Amara Okafor:"
    assert split_off_name_tag("Wanjiku wa Kamau: Sawa.")[0] == "Wanjiku wa Kamau:"
    assert split_off_name_tag("Think about communication style: some people listen.") == (
        None, "Think about communication style: some people listen.")
    job = Job(source_duration_ms=9000, segments=[
        Segment(segment_id="s0", index=0, start_ms=0, end_ms=3000, speaker_id="B",
                edited_text="Piensa en el estilo: escuchan.",
                source_transcript="Think about communication style: they listen.",
                budget_ms=3000, audio_path="/a0.wav")])
    shown = kedapp_state.segments(job)[0]
    assert shown["speaker_name"] == "" and shown["source_text"].startswith("Think about communication style:")


def test_the_separated_background_lies_under_the_dub_and_gives_way_where_the_original_is_kept(tmp_path):
    from kauli.mixer import write_wav_mono
    rate = 8000
    voice, original = tmp_path / "v.wav", tmp_path / "o.wav"
    write_wav_mono(str(voice), np.full(rate, 0.2, dtype=np.float32), rate)           # a 1 s dubbed line at 0 s
    write_wav_mono(str(original), np.full(rate, 0.1, dtype=np.float32), rate)        # 1 s of original sound kept at 2 s
    placements = [dub_mix.Placement(0, str(voice), "A"), dub_mix.Placement(2000, str(original), None, bed=True)]
    underlay = np.full(rate * 4, 0.3, dtype=np.float32)                              # music through all 4 seconds
    voices, bed = dub_mix.build_stems(placements, 4000, rate, None, underlay)
    assert float(bed[rate // 2]) > 0 and float(voices[rate // 2]) > 0               # music under the dubbed line
    assert float(bed[int(rate * 2.5)]) < float(bed[rate // 2])  # the kept original replaces the music
    assert float(bed[int(rate * 3.5)]) > 0                                           # and the music carries on after it
    plain_voices, plain_bed = dub_mix.build_stems(placements, 4000, rate)
    assert float(plain_bed[rate // 2]) == 0  # no separation: the bed is as before


def test_the_separated_background_is_left_exactly_as_it_was_and_the_voices_give_way_when_too_loud(tmp_path):
    from kauli.mixer import write_wav_mono
    rate = 8000
    loud_voice = tmp_path / "v.wav"
    write_wav_mono(str(loud_voice), np.full(rate * 2, 0.9, dtype=np.float32), rate)        # a loud dubbed line
    placements = [dub_mix.Placement(0, str(loud_voice), "A")]
    music = np.full(rate * 4, 0.3, dtype=np.float32)                                        # the recording's own music
    voices, bed = dub_mix.build_stems(placements, 4000, rate, None, music)
    assert np.allclose(bed, music)                                                          # not lowered, not rescaled
    assert float(np.max(np.abs(voices + bed))) <= 10 ** (-3 / 20) + 1e-4  # voices came down
    assert float(voices[rate // 2]) < 0.9 and float(voices[rate // 2]) > 0
    quiet = tmp_path / "q.wav"
    write_wav_mono(str(quiet), np.full(rate, 0.1, dtype=np.float32), rate)
    voices2, bed2 = dub_mix.build_stems([dub_mix.Placement(0, str(quiet), "A")], 4000, rate, None, music)
    assert np.allclose(bed2, music) and np.isclose(voices2[rate // 2], 0.1, atol=1e-4)  # no boost


def test_one_loud_moment_in_the_music_turns_the_voice_down_only_there():
    rate = 8000
    voices = np.full(rate * 6, 0.4, dtype=np.float32)
    music = np.full(rate * 6, 0.1, dtype=np.float32)
    music[rate * 2: rate * 3] = 0.99                                                 # one very loud second
    gain = dub_mix._voice_gain_beside(voices, music)
    assert np.isclose(gain[rate // 2], 1.0) and np.isclose(gain[rate * 5], 1.0)       # untouched away from it
    assert np.isclose(gain[int(rate * 2.5)], 0.35)                                   # and lowered inside it
