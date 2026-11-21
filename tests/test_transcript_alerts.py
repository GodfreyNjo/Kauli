"""Staff get one email when speech recognition gives a customer a very poor transcript, and only then."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from kauli.models import Job, Segment  # noqa: E402
from webapp import transcript_alerts  # noqa: E402


def _job(texts, conf, asr="groq-whisper", minutes=60.0):
    segs = [Segment(segment_id=f"s{i}", index=i, start_ms=i * 3000, end_ms=i * 3000 + 2500, source_transcript=t,
                    source_confidence=conf) for i, t in enumerate(texts)]
    providers = {"asr": asr, "mt": "stub", "tts": "stub"}
    return Job(segments=segs, providers=providers, source_duration_ms=int(minutes * 60000))


def _speech(n=200):
    return [f"this is sentence number {i} about the budget and the plan for the year ahead" for i in range(n)]


def test_a_good_transcript_raises_nothing():
    assert transcript_alerts.problems(_job(_speech(), 0.8), "groq-whisper") == []


def test_unsure_and_looping_output_is_poor():
    looping = ["I think I can tell him that he's all doing."] * 60 + _speech(140)
    why = transcript_alerts.problems(_job(looping, 0.42), "groq-whisper")
    assert any("mean confidence" in w for w in why) and any("repeat" in w for w in why)
    assert any("below 0.6" in w for w in why)


def test_next_to_no_text_for_a_long_recording_is_poor_whatever_the_provider():
    blank = [""] * 15
    for provider in ("transkriptor", "groq-whisper"):
        why = transcript_alerts.problems(_job(blank, 1.0, asr=provider, minutes=115), provider)
        assert why and "almost no text" in why[0]


def test_a_provider_with_no_real_confidence_is_not_judged_on_it():
    assert transcript_alerts.problems(_job(_speech(), 0.9, asr="transkriptor"), "transkriptor") == []
    assert transcript_alerts.problems(_job(_speech(), 0.1, asr="transkriptor"), "transkriptor") == []


def test_reused_typed_and_placeholder_transcripts_are_never_judged():
    for provider in ("reused", "manual", "stub"):
        assert transcript_alerts.problems(_job([""] * 15, 0.0, asr=provider, minutes=115), provider) == []


def test_a_short_clip_with_little_speech_is_not_flagged():
    assert transcript_alerts.problems(_job(["hello"], 0.9, minutes=0.5), "groq-whisper") == []


def test_staff_are_emailed_once_per_order_with_what_to_look_at(env, wav_bytes, monkeypatch):
    order = env.db.get_order(env.order_from(env.place(wav_bytes))["id"])
    sent = []
    monkeypatch.setattr(transcript_alerts.notifications, "notify_staff",
                        lambda subject, body, sender_name="": sent.append((subject, body)))
    bad = _job([""] * 15, 1.0, asr="transkriptor", minutes=115)
    assert transcript_alerts.check(order, bad) is True
    assert transcript_alerts.check(order, bad) is False                      # a retry never sends it twice
    assert len(sent) == 1
    subject, body = sent[0]
    assert order["id"][:8] in subject and "transkriptor" in subject
    assert f"/staff/orders/{order['id']}" in body and "almost no text" in body
    assert "switch the speech recognition" in body
    good = env.db.get_order(env.order_from(env.place(wav_bytes + b"\x00" * 4))["id"])
    assert transcript_alerts.check(good, _job(_speech(), 0.8)) is False and len(sent) == 1


def test_the_worker_sends_the_check_and_a_failing_check_never_fails_the_order():
    source = (Path(__file__).parent.parent / "webapp" / "worker.py").read_text(encoding="utf-8")
    assert "transcript_alerts.check(order, job)" in source
    assert "except Exception:  # noqa: BLE001 - bookkeeping and heads-ups must never fail a finished order" in source
