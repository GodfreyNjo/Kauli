"""Ereri: a comma or full stop stays with the word or [TAG] it follows, in the editor cells and in the subtitles."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from kauli.models import Job, Segment  # noqa: E402
from kauli.subtitles import to_srt  # noqa: E402
from webapp import cell_words  # noqa: E402


def _texts(env, text):
    return [t["text"] for t in env.app._tokenize_with_speaker_tag(text)]


def test_punctuation_after_a_tag_is_part_of_that_cell():
    got = cell_words.split_words("[INAUDIBLE], we met [APPLAUSE]. Then")
    assert got == ["[INAUDIBLE],", "we", "met", "[APPLAUSE].", "Then"]
    assert cell_words.split_words("[INAUDIBLE][APPLAUSE]") == ["[INAUDIBLE]", "[APPLAUSE]"]  # two tags: two cells
    assert cell_words.split_words("a [MUSIC PLAYING]; b") == ["a", "[MUSIC PLAYING];", "b"]


def test_a_stray_comma_or_full_stop_joins_the_word_before_it():
    got = cell_words.split_words("[INAUDIBLE] . Neema ya yesu ije?")
    assert got == ["[INAUDIBLE].", "Neema", "ya", "yesu", "ije?"]
    assert cell_words.split_words("Thank you , sir ...") == ["Thank", "you,", "sir..."]
    assert cell_words.split_words(". hello") == [".", "hello"]                              # nothing before it to join


def test_the_editor_cells_never_hold_a_lone_punctuation_mark(env):
    texts = ("[INAUDIBLE], and then [INAUDIBLE]. May the grace", "Habari yenu . Asante , sana .",
             "kuna moja iko [inadible] Ranch,")
    for text in texts:
        cells = _texts(env, text)
        assert not [c for c in cells if c.strip(".,;:!?…") == ""], cells
    assert _texts(env, "RIGATHI GACHAGUA: hello .") == ["RIGATHI GACHAGUA:", "hello."]  # speaker tag: one cell


def _srt(text):
    seg = Segment(segment_id="s0", index=0, start_ms=0, end_ms=9000, source_language="sw", edited_text=text,
                  source_edited_transcript=text)
    return to_srt(Job(segments=[seg], source_duration_ms=9000))


def test_subtitles_never_show_a_caption_that_is_only_punctuation_or_starts_with_it():
    srt = _srt("[INAUDIBLE], and then we went home. [INAUDIBLE]. May the grace of Jesus come?")
    lines = [ln for ln in srt.splitlines() if ln and not ln.isdigit() and "-->" not in ln]
    assert lines, srt
    for ln in lines:
        assert ln.strip(".,;:!?… ") != "", srt
        assert ln.lstrip()[0] not in ".,;:!?…", srt
    assert "[INAUDIBLE]," in srt and "[INAUDIBLE]." in srt
