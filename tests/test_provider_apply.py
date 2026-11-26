"""A provider chosen on an order's page: asked "this order or the next ones", and for this order the voices are made again."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import _staff, dub  # noqa: E402,F401
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import kedapp_render, provider_apply, provider_health  # noqa: E402


def _use_azure(env, order):
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET tts = 'azure' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()


def _apply(env, order, kind="tts", provider="piper"):
    return env.client.post(f"/staff/orders/{order['id']}/apply-provider", data={"kind": kind, "provider": provider},
                           follow_redirects=False)


def test_choosing_this_order_moves_it_to_the_provider_and_makes_every_voice_line_again(env, dub, monkeypatch):
    _staff(env)
    _use_azure(env, dub)
    monkeypatch.setattr(provider_health, "valid_switch", lambda order, kind, name: None)
    seen = {}

    def fake_resynthesize(order, job, level, only_speaker=None):
        seen["order_provider"] = order["tts"]
        seen["stale"] = sorted(s.segment_id for s in job.segments if s.audio_stale)
        return seen["stale"]
    monkeypatch.setattr(kedapp_render, "resynthesize_stale", fake_resynthesize)
    monkeypatch.setattr(kedapp_render, "rebuild_mix", lambda order, job: seen.setdefault("mixed", True))
    reply = _apply(env, dub)
    assert reply.status_code == 303 and "notice=" in reply.headers["location"]
    provider_apply.wait(dub["id"])
    assert env.db.get_order(dub["id"])["tts"] == "piper"                      # the order keeps the new provider
    assert seen["order_provider"] == "piper" and seen["stale"] == ["s0", "s1", "s2"] and seen["mixed"]
    notes = " ".join(m["body"] for m in env.db.list_messages(dub["id"], True))
    assert "switched to Piper" in notes and "Every voice line was made again with Piper" in notes


def test_a_dubbing_switch_for_an_order_with_no_ai_voices_is_refused_and_changes_nothing(env, dub, monkeypatch):
    _staff(env)
    monkeypatch.setattr(provider_health, "valid_switch", lambda order, kind, name: None)
    reply = _apply(env, dub)                                                    # the fixture's order has the stand-in voice
    assert reply.status_code == 303 and "error=" in reply.headers["location"]
    assert env.db.get_order(dub["id"])["tts"] == "stub"


def test_the_order_page_asks_this_order_or_next_orders_and_the_models_page_does_not(env, dub):
    _staff(env)
    page = env.client.get(f"/staff/orders/{dub['id']}").text
    assert 'id="pf-ask"' in page and "This order" in page and "Next orders" in page
    assert f"/staff/orders/{dub['id']}/apply-provider" in page
    assert 'id="pf-ask"' not in env.client.get("/staff/models").text
