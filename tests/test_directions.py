"""Brackets an editor writes guide the voice: performed where a voice can, never read out, captions kept."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli import directions, dub_markup  # noqa: E402
from kauli.models import Segment  # noqa: E402
from webapp import kedapp_render, kedapp_voices  # noqa: E402


def test_square_and_round_directions_become_tags_and_captions_do_not():
    assert directions.as_tags("Sent. [LAUGHS]") == "Sent. {e:laughs}"
    assert directions.as_tags("[ON PHONE] I did it.") == "{e:on the phone} I did it."
    assert directions.as_tags('(emitating guest voice) "Bring wine."') == '{e:imitating guest voice} "Bring wine."'
    assert directions.as_tags("(IMITATIONG GUEST'S VOICE) No.") == "{e:imitating guest's voice} No."
    assert directions.as_tags("(pleading) Help me.") == "{e:pleading} Help me."
    for mood in ("in disbelief", "coldly, serious", "disappointed", "impatient", "hesitant", "sternly"):
        assert directions.as_tags(f"({mood}) No.") == f"{{e:{mood}}} No.", mood
    for line in ("Welcome. [APPLAUSE]", "[MUSIC PLAYING]", "[crowd shouting]", "The boss (and founder) is in."):
        assert directions.as_tags(line) == line


def test_a_second_speakers_label_inside_a_line_is_not_said():
    assert directions.as_tags("Forget what? GUEST: I came yesterday.\n\nMAYOYO: Yeah.") == \
        "Forget what? I came yesterday. Yeah."
    assert directions.as_tags("Note: bring it at 5 PM: sharp.") == "Note: bring it at 5 PM: sharp."


def test_captions_leave_out_the_notes_to_the_voice_but_keep_sound_captions():
    assert dub_markup.written_text('And you said, (imitating a woman) "no." [LAUGHS]') == 'And you said, "no." [LAUGHS]'
    assert dub_markup.written_text("The boss (and founder) is in.") == "The boss (and founder) is in."


def test_the_voice_gets_the_words_with_directions_as_tags_and_names_left_out():
    seg = Segment(segment_id="s", index=0, start_ms=0, end_ms=1000, edited_text="MAYOYO: Sent. [LAUGHS] [APPLAUSE]")
    assert kedapp_render.spoken_words(seg) == "Sent. {e:laughs}"


def test_a_voice_that_can_act_gets_the_tags_on_a_copy_and_others_only_the_words():
    order = {"tts": "elevenlabs", "id": "x"}
    eleven = SimpleNamespace(name="elevenlabs", model="eleven_multilingual_v2")
    voice, text = kedapp_voices.performed(order, "premium", eleven, "Sent. {e:laughs}")
    assert text == "Sent. [laughs]" and voice.model == "eleven_v3" and eleven.model == "eleven_multilingual_v2"
    piper = SimpleNamespace(name="piper", model="")
    voice, text = kedapp_voices.performed(order, "premium", piper, "Sent. {e:laughs}")
    assert text == "Sent." and voice is piper
