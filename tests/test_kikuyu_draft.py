"""The Kikuyu draft: off unless switched on, never loses an order, fills every line at a low confidence, and measures
itself.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import wav_bytes  # noqa: E402,F401
from kauli.models import Segment  # noqa: E402
from kauli.providers import asr_kikuyu_draft as draft, get_asr  # noqa: E402


@pytest.fixture
def clip(tmp_path, wav_bytes):
    path = tmp_path / "kikuyu.wav"
    path.write_bytes(wav_bytes)
    return str(path)


def test_it_is_off_until_switched_on_and_the_library_is_installed(monkeypatch):
    monkeypatch.delenv("KAULI_KIKUYU_DRAFT", raising=False)
    monkeypatch.setenv("KAULI_KIKUYU_ENGINE", "omnilingual")
    assert draft.asr_name() == "manual"
    monkeypatch.setenv("KAULI_KIKUYU_DRAFT", "on")
    monkeypatch.setattr(draft.importlib.util, "find_spec", lambda name: None)
    assert draft.asr_name() == "manual"                                   # on, but the model library is missing
    monkeypatch.setattr(draft.importlib.util, "find_spec", lambda name: object())
    assert draft.asr_name() == "kikuyu-draft" and isinstance(get_asr("kikuyu-draft"), draft.KikuyuDraftASR)


def test_every_chunk_gets_a_low_confidence_draft_for_a_person_to_correct(clip):
    seen = []
    def drafts(clips):
        seen.append(len(clips))
        return [f"ũhoro {i}" for i in range(len(clips))]
    asr = draft.KikuyuDraftASR(transcriber=drafts)
    segments = asr.transcribe(clip, "ki")
    assert len(segments) >= 4 and seen == [len(segments)]
    assert all(s.source_transcript.startswith("ũhoro") for s in segments)
    assert all(s.source_confidence == draft.DRAFT_CONFIDENCE for s in segments)
    assert asr.used_name == "kikuyu-draft" and "must be corrected" in asr.notes[0]
    assert draft.DRAFT_CONFIDENCE < 0.85                              # below the editor threshold: all flagged


def test_a_failing_model_leaves_the_lines_empty_exactly_as_manual_typing_does(clip):
    def broken(clips):
        raise RuntimeError("out of memory")
    asr = draft.KikuyuDraftASR(transcriber=broken)
    segments = asr.transcribe(clip, "ki")
    assert segments and all(s.source_transcript == "" and s.source_confidence == 0.0 for s in segments)
    assert asr.used_name == "manual" and "typed from scratch" in asr.notes[0]


def test_chunks_the_model_could_not_read_stay_empty(clip):
    asr = draft.KikuyuDraftASR(transcriber=lambda clips: ["ũhoro", "", "ngatho"])
    segments = asr.transcribe(clip, "ki")
    assert [bool(s.source_transcript) for s in segments][:3] == [True, False, True]
    assert all(s.source_transcript == "" for s in segments[3:])


def test_error_rates_say_how_much_a_person_must_fix():
    perfect = draft.error_rates("Gĩkũyũ nĩ rũthiomi", "gĩkũyũ nĩ rũthiomi")
    assert perfect == {"cer": 0.0, "wer": 0.0}
    some = draft.error_rates("ũhoro wa mũthenya", "uhoro wa muthenya")
    assert 0 < some["cer"] < 0.2 and some["wer"] == pytest.approx(2 / 3)
    assert draft.error_rates("a b c d", "")["wer"] == 1.0


class _Sunflower:
    """Stands in for SunflowerASR run through faster-whisper."""
    def __init__(self, lines=None, error=None):
        self.lines, self.error, self.languages = lines or [], error, []

    def transcribe(self, audio_path, language):
        self.languages.append(language)
        if self.error:
            raise self.error
        return [Segment(segment_id=f"seg_{i + 1:04d}", index=i, start_ms=a, end_ms=b, source_language=language,
                        source_transcript=text, source_confidence=0.9) for i, (a, b, text) in enumerate(self.lines)]


def test_sunflower_is_the_default_and_waits_for_its_model_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("KAULI_KIKUYU_DRAFT", "on")
    monkeypatch.delenv("KAULI_KIKUYU_ENGINE", raising=False)
    monkeypatch.setenv("KAULI_KIKUYU_SUNFLOWER_DIR", str(tmp_path))
    assert draft.engine() == "sunflower" and draft.asr_name() == "manual"          # switched on, model not there yet
    (tmp_path / "model.bin").write_bytes(b"x")
    assert draft.asr_name() == "kikuyu-draft"
    monkeypatch.delenv("KAULI_KIKUYU_SUNFLOWER_DIR")
    assert draft.sunflower_dir().name == "kikuyu-sunflower"                      # beside the other speech models


def test_sunflower_drafts_the_whole_recording_with_its_timings_all_flagged(clip):
    model = _Sunflower([(0, 2100, "Ũhoro waku?"), (2100, 2600, "  "), (2600, 5000, "Nĩ mwega mũno.")])
    asr = draft.KikuyuDraftASR(whisper=model)
    segments = asr.transcribe(clip, "ki")
    assert model.languages == [draft.SUNFLOWER_LANGUAGE] == ["tk"]                   # the model's token for Kikuyu
    assert [(s.start_ms, s.source_transcript) for s in segments] == [(0, "Ũhoro waku?"), (2600, "Nĩ mwega mũno.")]
    assert [s.segment_id for s in segments] == ["seg_0001", "seg_0002"]
    assert {s.source_language for s in segments} == {"ki"}
    assert all(s.source_confidence == draft.DRAFT_CONFIDENCE for s in segments)
    assert asr.used_name == "kikuyu-draft" and "must be corrected" in asr.notes[0]


def test_sunflower_failing_or_hearing_nothing_hands_over_chunks_to_type(clip):
    asr = draft.KikuyuDraftASR(whisper=_Sunflower(error=MemoryError("no room")))
    segments = asr.transcribe(clip, "ki")
    assert segments and all(s.source_transcript == "" for s in segments)
    assert asr.used_name == "manual" and "typed from scratch" in asr.notes[0]
    quiet = draft.KikuyuDraftASR(whisper=_Sunflower([]))
    assert quiet.transcribe(clip, "ki") and "heard no speech" in quiet.notes[0]
