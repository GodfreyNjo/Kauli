"""Kauli's voice recommendation: the right voice for each speaker, the reason, and nothing changed until a yes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli.voice_match import recommend  # noqa: E402
from test_voice_match import _voice  # noqa: E402

VOICES = [
    _voice("m-young-0000001", "Liam", "male", "american", "young", "conversational"),
    _voice("m-deep-00000002", "Bill", "male", "american", "old", "conversational"),
    _voice("f-young-0000003", "Jessica", "female", "american", "young", "conversational"),
    _voice("f-mature-000004", "Matilda", "female", "american", "middle_aged", "conversational"),
]


def _speaker(sid, gender, pitch, lines=10, name="", pace=12.0):
    return {"id": sid, "gender": gender, "pitch": pitch, "lines": lines, "name": name, "pace": pace}


def test_each_speaker_gets_a_voice_that_matches_how_they_sound_and_says_why():
    picks = {r["speaker"]: r for r in recommend([_speaker("A", "male", 150.0, pace=17.0), _speaker("B", "male", 95.0),
                                                 _speaker("C", "female", 230.0), _speaker("D", "female", 180.0)],
                                                VOICES, "en")}
    assert [picks[s]["voice"] for s in "ABCD"] == ["m-young-0000001", "m-deep-00000002", "f-young-0000003",
                                                    "f-mature-000004"]
    assert "sounds male" in picks["A"]["reason"] and "talks fast" in picks["A"]["reason"]
    assert "deeper voice" in picks["B"]["reason"] and "female, young" in picks["C"]["reason"]


def test_two_labels_with_one_name_are_one_person_with_one_voice():
    picks = recommend([_speaker("SPK_1", "female", 225.0, 40, "GUEST"), _speaker("SPK_5", None, None, 8, "Guest"),
                       _speaker("SPK_3", "male", 120.0, 90, "MAYOYO")], VOICES, "en")
    voice = {r["speaker"]: r["voice"] for r in picks}
    assert voice["SPK_1"] == voice["SPK_5"] and voice["SPK_1"].startswith("f-") and voice["SPK_3"].startswith("m-")


def test_with_no_voices_there_is_nothing_to_recommend():
    assert recommend([_speaker("A", "male", 120.0)], [], "en") == []


def test_a_standard_voices_gender_is_read_from_its_label():
    from webapp.kedapp_voices import _gender_in
    assert _gender_in("Amy - US English (female)") == "female" and _gender_in("Alan - British English (male)") == "male"
    assert _gender_in("Rafiki (male)") == "male" and _gender_in("Default voice") == ""
