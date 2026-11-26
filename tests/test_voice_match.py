"""Choosing the ready-made voice that fits each speaker of a dub."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli.voice_match import choose_voices  # noqa: E402

def _voice(voice_id, name, gender, accent, age, use_case):
    return {"id": voice_id, "name": name, "gender": gender, "accent": accent, "age": age, "use_case": use_case}


VOICES = [
    _voice("m-narrator-0001", "Brian", "male", "american", "middle_aged", "narration"),
    _voice("m-chat-00000002", "Adam", "male", "american", "middle_aged", "conversational"),
    _voice("f-chat-00000003", "Rachel", "female", "american", "young", "conversational"),
    _voice("f-african-000004", "Zuri", "female", "african", "middle_aged", "conversational"),
    _voice("m-announce-00005", "Clyde", "male", "british", "old", "announcer"),
]


def test_each_speaker_gets_a_voice_of_their_own_gender():
    chosen = choose_voices({"A": "male", "B": "female"}, VOICES, "en")
    by_id = {v["id"]: v for v in VOICES}
    assert by_id[chosen["A"]]["gender"] == "male" and by_id[chosen["B"]]["gender"] == "female"


def test_a_conversational_voice_beats_a_narrator_and_a_close_accent_wins_for_the_language():
    assert choose_voices({"A": "male"}, VOICES, "en")["A"] == "m-chat-00000002"
    assert choose_voices({"A": "female"}, VOICES, "sw")["A"] == "f-african-000004"      # African accent for Swahili


def test_speakers_of_the_same_gender_get_different_voices_until_the_provider_runs_out():
    two = choose_voices({"A": "male", "B": "male"}, VOICES, "en")
    assert two["A"] != two["B"]
    four = choose_voices({"A": "male", "B": "male", "C": "male", "D": "male"}, VOICES, "en")
    assert len(set(four.values())) == 3 and all(v.startswith("m-") for v in four.values())  # three men to share


def test_an_unknown_gender_still_gets_the_best_voice_left_and_no_voices_breaks_nothing():
    chosen = choose_voices({"A": None, "B": "female"}, VOICES, "en")
    assert chosen["A"] and chosen["A"] != chosen["B"]
    assert choose_voices({"A": "male"}, [], "en") == {}
