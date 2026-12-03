"""What is changed in the transcript editor reaches the dubbing editor, and the layout follows into the translation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli.models import Job, Segment, carry_paragraphs, set_italic, wholly_italic  # noqa: E402
from test_kedapp import dub, env, wav_bytes, _staff  # noqa: E402,F401


def _manifest(order):
    return Job.load(str(Path(order["outdir"]) / "manifest.json"))


def _line(i, **kw):
    return Segment(segment_id=f"s{i}", index=i, start_ms=i * 1000, end_ms=i * 1000 + 900, **kw)


def test_every_break_in_the_transcript_is_put_on_the_translation():
    lines = [_line(0, para_start_source=True), _line(1), _line(2, para_start_target=True)]
    assert carry_paragraphs(lines) and [s.para_start_target for s in lines] == [True, False, True]
    assert not carry_paragraphs(lines)


def test_italics_cover_the_words_and_leave_the_speakers_name():
    assert wholly_italic("<i>Habari yako</i>.") and wholly_italic("AMARA: <i>Habari</i> <i>yako</i>")
    assert not wholly_italic("<i>Habari</i> yako") and not wholly_italic("Habari yako")
    assert set_italic("AMARA: How are you?", True) == "AMARA: <i>How are you?</i>"
    assert set_italic("AMARA: <i>How are you?</i>", False) == "AMARA: How are you?"


def test_new_words_saved_in_the_transcript_editor_mark_the_dubbed_line_to_be_voiced_again(env, dub):
    _staff(env)
    seg = next(s for s in _manifest(dub).segments if s.segment_type != "gap" and s.audio_path)
    assert not seg.audio_stale
    url = f"/staff/orders/{dub['id']}/segments/{seg.segment_id}/save"
    same = env.client.post(url, json={"text": seg.final_text})
    assert same.status_code == 200, same.text
    assert not next(s for s in _manifest(dub).segments if s.segment_id == seg.segment_id).audio_stale
    env.client.post(url, json={"text": "Entirely different words now.", "para_start": True})
    after = next(s for s in _manifest(dub).segments if s.segment_id == seg.segment_id)
    assert after.audio_stale and after.para_start_target
