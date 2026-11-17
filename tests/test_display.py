"""What customers read: speaker labels become "Speaker n", and the payment page says when the result is ready."""
from webapp import display, tat


def test_machine_speaker_labels_read_as_people_would_write_them():
    assert display.speaker_name("SPK_1") == "Speaker 1"
    assert display.speaker_name("SPEAKER_00") == "Speaker 1" and display.speaker_name("SPEAKER_01") == "Speaker 2"
    assert display.speaker_name("Amara") == "Amara" and display.speaker_name(None) == ""


def _order(tier, service, minutes, plan="free"):
    return {"review_tier": tier, "service_level": service, "duration_minutes": minutes, "tier": plan, "is_rush": 0}


def test_instant_ai_says_minutes_and_grows_with_the_length():
    assert display.delivery_estimate(_order("ai", "transcribe", 2)) == "Ready in about 5 minutes after you pay."
    assert display.delivery_estimate(_order("ai", "transcribe", 2), paid=True) == "Ready in about 5 minutes."
    long_one = display.delivery_estimate(_order("ai", "dub", 180))
    assert "hours" in long_one and "minutes" not in long_one


def test_human_review_is_rounded_up_and_never_shorter_than_the_staff_deadline():
    for service in ("transcribe", "translate", "dub"):
        for minutes in (1, 10, 60, 180):
            hours = tat.compute_deadlines("free", service, minutes)["client_tat_hours"]
            text = display.delivery_estimate(_order("human", service, minutes))
            days = text.split("within ")[1].split(" days")[0]
            promised = 12 if "12 hours" in text else 24 if "24 hours" in text else 24 * int(days)
            assert promised >= hours, (service, minutes, text)
    assert display.delivery_estimate(_order("human", "transcribe", 2)).startswith("Ready within 24 hours")
    assert display.delivery_estimate({}) == ""


def test_short_human_files_get_a_shorter_window_and_long_ones_a_realistic_one():
    short = tat.compute_deadlines("free", "transcribe", 2)["client_tat_hours"]
    hour = tat.compute_deadlines("free", "transcribe", 60)["client_tat_hours"]
    three = tat.compute_deadlines("free", "transcribe", 180)["client_tat_hours"]
    assert short < 24 < hour < three and three > 48
