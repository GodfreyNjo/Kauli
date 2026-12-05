"""An order still waiting for payment can be cancelled by its owner in one step, from the home page banner or the pay
page; nothing else can be cancelled this way. Also: the order window's choices open one at a time, and a dub started
from a cloud link can still take a file from the device."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import engagement  # noqa: E402

STATIC = Path(__file__).parent.parent / "webapp" / "static"


def _order(env, oid, status="pending_payment", owner="u1", recording=None):
    env.db.create_order(oid, owner, "Short film.mp4", str(recording or "/tmp/none.wav"), "sw", "en", "free",
                        "stub", "stub", "stub", "/tmp/none-out")
    env.db.set_order_billing(oid, "transcribe", 10.0, 4.5, review_tier="ai")
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = ?, created_at = ? WHERE id = ?", (status, time.time(), oid))
    conn.commit()
    conn.close()


def test_the_owner_cancels_an_unpaid_order_and_its_recording_goes(env):
    recording = Path(env.app.UPLOAD_DIR) / "cancel-me.wav"
    recording.parent.mkdir(parents=True, exist_ok=True)
    recording.write_bytes(b"RIFF")
    _order(env, "c1", recording=recording)
    card = engagement.next_step("u1")
    assert card["cancel_url"] == "/account/orders/c1/cancel" and card["text"] == "Short film.mp4 · $4.50"
    home = env.client.get("/account/home").text
    assert 'action="/account/orders/c1/cancel"' in home and "Cancel order" in home
    assert 'action="/account/orders/c1/cancel"' in env.client.get("/account/orders/c1/pay").text
    r = env.client.post("/account/orders/c1/cancel")
    assert r.status_code == 303 and r.headers["location"] == "/account/home?cancelled=1"
    assert env.db.get_order("c1")["status"] == "deleted" and not recording.exists()
    assert "Order cancelled. Nothing was charged." in env.client.get("/account/home?cancelled=1").text
    assert engagement.next_step("u1") is None or engagement.next_step("u1")["state"] != "waiting_to_pay"


def test_only_unpaid_orders_of_your_own_can_be_cancelled(env):
    _order(env, "c2", status="queued")
    env.client.post("/account/orders/c2/cancel")
    assert env.db.get_order("c2")["status"] == "queued"                          # paid work is not cancelled here
    env.db.get_or_create_user("u2", "other@example.com", "client")
    _order(env, "c3", owner="u2")
    env.client.post("/account/orders/c3/cancel")
    assert env.db.get_order("c3")["status"] == "pending_payment"                  # someone else's order is untouched


def test_order_window_rows_open_one_at_a_time_and_a_cloud_dub_keeps_the_device_upload():
    page = (Path(__file__).parent.parent / "webapp" / "templates" / "client_dashboard.html").read_text(encoding="utf-8")
    assert '<details class="ow-sec" name="ow-acc" id="hr-options">' in page and 'id="sec-review-v"' in page
    assert 'name="ow-acc" id="extras"' in page
    sections = (STATIC / "order_sections.js").read_text(encoding="utf-8")
    assert 'details.ow-sec, details#extras' in sections and 'closest("#sec-delivery, #sec-service")' in sections
    wizard = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert "hrOptions.open = !isAiTier" not in wizard                              # never opened over another row
    window = (STATIC / "order_window.js").read_text(encoding="utf-8")
    assert 'if (source === "cloud") { linkFirst = true; return "upload"; }' in window
