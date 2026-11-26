"""The Kikuyu draft: off unless switched on, never loses an order, fills every line at a low confidence, and measures
itself.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import wav_bytes  # noqa: E402,F401
from kauli.providers import asr_kikuyu_draft as draft, get_asr  # noqa: E402


@pytest.fixture
def clip(tmp_path, wav_bytes):
    path = tmp_path / "kikuyu.wav"
    path.write_bytes(wav_bytes)
    return str(path)


def test_it_is_off_until_switched_on_and_the_library_is_installed(monkeypatch):
    monkeypatch.delenv("KAULI_KIKUYU_DRAFT", raising=False)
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
