"""Staff can keep the original-language text from a client (it was only a working aid): the client then sees,
downloads and exports the final translation only. Staff still see everything."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_media_preview import _finished  # noqa: E402
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from kauli.models import Job, Segment  # noqa: E402
from webapp import client_view  # noqa: E402

SW1, EN1 = "Habari yenu wote.", "Hello everyone."
SW2, EN2 = "Asanteni sana.", "Thank you very much."


def _srt(text):
    return f"1\n00:00:00,000 --> 00:00:02,000\n{text}\n"


def _translated(env, wav_bytes):
    order = _finished(env, wav_bytes)
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET service_level = 'translate', source_lang = 'ki', target_lang = 'en', "
                 "mt = 'azure-translate' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    order = env.db.get_order(order["id"])
    segs = [Segment(segment_id="s1", index=0, start_ms=0, end_ms=2000, source_language="sw",
                    source_edited_transcript=SW1, edited_text=EN1),
            Segment(segment_id="s2", index=1, start_ms=2000, end_ms=4000, source_language="sw",
                    source_edited_transcript=SW2, edited_text=EN2)]
    out = Path(order["outdir"])
    Job(segments=segs, source_language="ki", target_language="en", providers={}).save(out / "manifest.json")
    (out / "transcript_ki.srt").write_text(_srt(SW1), encoding="utf-8")
    (out / "subs_en.srt").write_text(_srt(EN1), encoding="utf-8")
    return order


def _get(env, order, path):
    return env.client.get(f"/account/orders/{order['id']}{path}")


def test_the_client_sees_both_columns_until_staff_hide_the_original(env, wav_bytes):
    order = _translated(env, wav_bytes)
    page = _get(env, order, "").text
    assert SW1 in page and EN1 in page and "Source transcript (.srt)" in page and 'class="tx-same"' not in page
    assert SW1 in _get(env, order, "/download/txt").text


def test_with_the_original_hidden_the_client_sees_only_the_translation_everywhere(env, wav_bytes):
    order = _translated(env, wav_bytes)
    env.db.set_flag(f"hide_source_{order['id']}", "1")
    page = _get(env, order, "").text
    assert EN1 in page and EN2 in page and SW1 not in page and SW2 not in page
    assert 'class="tx-same"' in page and "Source transcript (.srt)" not in page and 'name="tx-side"' not in page
    txt = _get(env, order, "/download/txt")
    assert EN1 in txt.text and SW1 not in txt.text
    assert _get(env, order, "/download/docx").status_code == 200
    assert _get(env, order, "/download/transcript").status_code == 404        # the original-language file is not served
    for side in ("source", "target"):                                           # the Download window asks for "source"
        got = _get(env, order, f"/export?format=txt&side={side}").text
        assert EN1 in got and SW1 not in got
    srt = _get(env, order, "/download/srt")
    assert srt.status_code == 200 and SW1 not in srt.text


def test_staff_always_see_the_original_and_can_switch_it(env, wav_bytes):
    order = _translated(env, wav_bytes)
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    staff = {**dict(env.db.get_user("s1")), "client_scope_id": "s1"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: staff)
    assert env.db.get_flag(f"hide_source_{order['id']}", "") != "1"
    r = env.client.post(f"/staff/orders/{order['id']}/client-source", data={"hide": "1"})
    assert r.status_code == 303 and client_view.hidden(order) is True
    assert client_view.hidden(order, staff) is False and client_view.side(order, "source", staff) == "source"
    editor = env.client.get(f"/staff/orders/{order['id']}/editor").text
    assert "Show the original text to the client" in editor
    assert SW1 in env.client.get(f"/account/orders/{order['id']}/download/txt").text   # staff still get the original
    env.client.post(f"/staff/orders/{order['id']}/client-source", data={"hide": "0"})
    assert client_view.hidden(order) is False
    editor = env.client.get(f"/staff/orders/{order['id']}/editor").text
    assert "Hide the original text from the client" in editor


def test_a_client_cannot_switch_it(env, wav_bytes):
    order = _translated(env, wav_bytes)
    r = env.client.post(f"/staff/orders/{order['id']}/client-source", data={"hide": "1"})
    assert r.status_code in (302, 303, 307) and client_view.hidden(order) is False
