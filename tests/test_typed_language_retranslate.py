"""An order typed by hand in another language (Swahili typed for Kikuyu audio) can be translated from what was typed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from kauli.models import Job, Segment  # noqa: E402


class _MT:
    def __init__(self):
        self.calls = []

    def translate(self, text, target_chars, source_lang="sw", target_lang="en"):
        self.calls.append((text, source_lang, target_lang))
        out = f"EN:{text}"
        return {"literal": out, "spoken": out, "shorter": None, "longer": None, "notes": "", "confidence": 0.9,
                "flags": []}


def _staff(env):
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    staff = {**dict(env.db.get_user("s1")), "client_scope_id": "s1"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: staff)


def _manual_order(env, wav_bytes, asr="manual"):
    o = env.order_from(env.place(wav_bytes))
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET source_lang = 'ki', target_lang = 'en', asr = ?, tts = 'stub' WHERE id = ?",
                 (asr, o["id"]))
    conn.commit()
    conn.close()
    o = env.db.get_order(o["id"])
    Path(o["outdir"]).mkdir(parents=True, exist_ok=True)
    segs = [
        Segment(segment_id="s0", index=0, start_ms=0, end_ms=3000, source_language="ki",
                source_edited_transcript="Habari yenu."),
        Segment(segment_id="s1", index=1, start_ms=3000, end_ms=6000, source_language="ki"),
        Segment(segment_id="s2", index=2, start_ms=6000, end_ms=9000, source_language="ki",
                source_edited_transcript="Asanteni sana.", edited_text="Thank you all."),
    ]
    Job(segments=segs, providers={"asr": asr, "mt": "azure-translate", "tts": "stub"}, source_duration_ms=9000).save(
        str(Path(o["outdir"]) / "manifest.json"))
    return o


def _run(env, order, **form):
    mt = _MT()
    env.monkeypatch.setattr(env.app, "get_mt", lambda name: mt)
    r = env.client.post(f"/staff/orders/{order['id']}/retranslate-all", data=form, follow_redirects=False)
    job = Job.load(str(Path(order["outdir"]) / "manifest.json"))
    return mt, r, {s.segment_id: s for s in job.segments}


def test_typed_swahili_is_translated_from_swahili_and_finished_or_untyped_segments_are_left_alone(env, wav_bytes):
    order = _manual_order(env, wav_bytes)
    _staff(env)
    mt, r, segs = _run(env, order, typed_in="sw")
    assert r.status_code == 303
    assert mt.calls == [("Habari yenu.", "sw", "en")]  # only the typed one, from Swahili
    assert segs["s0"].literal == "EN:Habari yenu." and segs["s0"].source_language == "sw"
    assert segs["s0"].translation_stale is False
    assert segs["s1"].literal == "" and segs["s1"].source_language == "ki"  # nothing typed yet
    assert segs["s2"].edited_text == "Thank you all." and segs["s2"].literal == ""   # a finished English line is kept


def test_without_the_choice_the_order_language_is_used_as_before(env, wav_bytes):
    order = _manual_order(env, wav_bytes)
    _staff(env)
    mt, _r, _segs = _run(env, order)
    assert mt.calls == [("Habari yenu.", "ki", "en")]


def test_an_order_with_a_speech_model_ignores_the_choice(env, wav_bytes):
    order = _manual_order(env, wav_bytes, asr="groq-whisper")
    _staff(env)
    mt, _r, segs = _run(env, order, typed_in="sw")
    assert mt.calls == [("Habari yenu.", "ki", "en")] and segs["s0"].source_language == "ki"


def test_the_editor_offers_the_button_only_for_a_hand_typed_order(env, wav_bytes):
    order = _manual_order(env, wav_bytes)
    other = _manual_order(env, wav_bytes, asr="groq-whisper")
    _staff(env)
    page = env.client.get(f"/staff/orders/{order['id']}/editor").text
    assert "Translate my Swahili text to" in page and 'name="typed_in" value="sw"' in page
    assert "Translate my Swahili text to" not in env.client.get(f"/staff/orders/{other['id']}/editor").text
