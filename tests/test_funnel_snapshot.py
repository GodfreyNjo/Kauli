"""The detailed snapshot under "What happened" in the sign-up analysis: language, length, service, review type, price,
status, payments, uploads and emails, all taken from the records."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_funnel_audit import _by, _client, _order, _upload  # noqa: E402,F401
from test_order_flow import env  # noqa: E402,F401
from webapp import funnel_audit  # noqa: E402


def _set_order(env, oid, **cols):
    conn = env.db.get_conn()
    for k, v in cols.items():
        conn.execute(f"UPDATE orders SET {k} = ? WHERE id = ?", (v, oid))
    conn.commit()
    conn.close()


def test_the_snapshot_shows_the_order_language_length_service_review_type_and_price(env):
    _client(env, "pay", "pay@example.com", "Brian Kamau")
    _order(env, "pay", "o1", "pending_payment", 10.83, 12.5, "town hall.mp4")
    _set_order(env, "o1", source_lang="en", target_lang="sw", service_level="translate", review_tier="human", is_rush=1)
    snap = _by(funnel_audit.analyse(), "pay")["snapshot"]
    order = snap["orders"][0]
    assert order["file"] == "town hall.mp4" and order["status"] == "Waiting for payment"
    chips = order["chips"]
    assert chips[0] == "English to Swahili"
    assert "12.5 min" in chips and "Transcription + translation" in chips and "Human-reviewed" in chips
    assert "$10.83" in chips and "Rush" in chips
    assert "ago" in order["placed"]


def test_an_instant_ai_order_on_free_minutes_is_labelled_that_way(env):
    _client(env, "free", "free@example.com", "Amina Otieno")
    _order(env, "free", "o2", "pending_payment", 0, 3.0)
    _set_order(env, "o2", review_tier="ai", is_free_preview=1)
    chips = _by(funnel_audit.analyse(), "free")["snapshot"]["orders"][0]["chips"]
    assert "Instant AI" in chips and "Free preview (covered by free minutes)" in chips
    assert "Transcription only" in chips and "3.0 min" in chips


def test_the_snapshot_lists_payments_uploads_and_emails_and_a_blank_account_says_so(env):
    _client(env, "idle", "idle@example.com", "Chidi Eze")
    blank = {x["k"]: x["v"] for x in _by(funnel_audit.analyse(), "idle")["snapshot"]["facts"]}
    assert blank["Order form"] == "never opened" and blank["Payments"] == "No payment attempts"
    assert blank["Emails sent"] == "No emails sent yet" and blank["Uploads"] == "0 file(s) uploaded"
    _client(env, "busy", "busy@example.com", "Dina Wanjiru")
    _upload(env, "busy")
    conn = env.db.get_conn()
    conn.execute("INSERT INTO payments (id, user_id, plan, amount_usd, currency, status, provider, created_at) "
                 "VALUES ('p1', 'busy', 'pay_as_you_go', 5.0, 'USD', 'failed', 'paystack', ?)", (time.time(),))
    conn.commit()
    conn.close()
    env.db.queue_onboarding_message("busy", "inactivity_nudge", "Still thinking it over?", "x")
    facts = {x["k"]: x["v"] for x in _by(funnel_audit.analyse(), "busy")["snapshot"]["facts"]}
    assert facts["Uploads"] == "1 file(s) uploaded"
    assert "1 payment attempt(s) (1 failed) via paystack" in facts["Payments"]
    assert "first-upload reminder" in facts["Emails sent"]


def test_the_page_shows_the_snapshot_to_staff(env):
    _client(env, "pay", "pay@example.com", "Brian Kamau")
    _order(env, "pay", "o1", "pending_payment", 10.83, 12.5, "town hall.mp4")
    _set_order(env, "o1", target_lang="sw", service_level="translate", review_tier="human")
    staff = {**dict(env.db.get_user("u1")), "role": "staff"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: staff)
    html = env.client.get("/staff/customers/analysis?partial=1").text
    assert "fa-snap-order" in html and "town hall.mp4" in html and "English to Swahili" in html
    assert "Human-reviewed" in html and "12.5 min" in html and "Waiting for payment" in html
