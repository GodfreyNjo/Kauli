"""What customers read: speaker labels become "Speaker n", and the payment page says when the result is ready."""
from webapp import display, tat


def test_machine_speaker_labels_read_as_people_would_write_them():
    assert display.speaker_name("SPK_1") == "Speaker 1"
    assert display.speaker_name("SPEAKER_00") == "Speaker 1" and display.speaker_name("SPEAKER_01") == "Speaker 2"
    assert display.speaker_name("Amara") == "Amara" and display.speaker_name(None) == ""


def test_the_delivery_estimate_matches_the_deadline_staff_work_to():
    ai = {"review_tier": "ai", "service_level": "transcribe", "duration_minutes": 10, "tier": "free", "is_rush": 0}
    assert display.delivery_estimate(ai) == "Ready in minutes after you pay."
    human = {**ai, "review_tier": "human"}
    hours = tat.compute_deadlines("free", "transcribe", 10)["client_tat_hours"]
    text = display.delivery_estimate(human)
    assert "checked by an editor" in text
    assert (f"about {round(hours / 24)} days" in text) if hours > 24 else (f"about {round(hours)} hours" in text)
    assert display.delivery_estimate({}) == ""
