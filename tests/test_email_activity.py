"""Staff can see, per customer, whether our emails were delivered and opened (from Brevo's own records)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import email_activity  # noqa: E402


def _ev(mid, kind, when, subject="Your Kauli order is ready"):
    return {"email": "judy@example.com", "date": when, "messageId": mid, "event": kind, "subject": subject}


SAMPLE = [
    _ev("<a>", "requests", "2026-11-15T16:48:09.000+03:00", "Welcome to Kauli"),
    _ev("<a>", "delivered", "2026-11-15T16:48:10.000+03:00", "Welcome to Kauli"),
    _ev("<a>", "loadedByProxy", "2026-11-15T17:13:56.417+03:00", "Welcome to Kauli"),
    _ev("<a>", "loadedByProxy", "2026-11-15T18:00:00.000+03:00", "Welcome to Kauli"),
    _ev("<b>", "requests", "2026-11-15T20:12:46.000+03:00"),
    _ev("<b>", "delivered", "2026-11-15T20:12:48.000+03:00"),
    _ev("<c>", "requests", "2026-11-15T19:00:00.000+03:00", "A receipt"),
    _ev("<c>", "hardBounces", "2026-11-15T19:00:02.000+03:00", "A receipt"),
    _ev("<d>", "requests", "2026-11-15T18:00:00.000+03:00", "A link"),
    _ev("<d>", "delivered", "2026-11-15T18:00:02.000+03:00", "A link"),
    _ev("<d>", "opened", "2026-11-15T18:05:00.000+03:00", "A link"),
    _ev("<d>", "clicks", "2026-11-15T18:06:00.000+03:00", "A link"),
]


def test_each_email_is_summarised_as_opened_delivered_only_bounced_or_clicked():
    rows = {r["subject"]: r for r in email_activity.summarise(SAMPLE)}
    assert rows["Welcome to Kauli"]["opens"] == 2 and rows["Welcome to Kauli"]["status"] == "Opened"
    assert rows["Your Kauli order is ready"]["status"] == "Delivered, not opened yet"
    assert rows["Your Kauli order is ready"]["tone"] == "wait" and rows["Your Kauli order is ready"]["opens"] == 0
    assert rows["A receipt"]["status"].startswith("Bounced") and rows["A receipt"]["tone"] == "bad"
    assert rows["A link"]["status"] == "Opened and clicked" and rows["A link"]["clicks"] == 1


def test_newest_first_and_times_respect_the_providers_timezone():
    rows = email_activity.summarise(SAMPLE)
    assert [r["subject"] for r in rows][0] == "Your Kauli order is ready"
    welcome = next(r for r in rows if r["subject"] == "Welcome to Kauli")
    assert welcome["sent"] == 1794750489.0                                    # 16:48:09 at +03:00 is 13:48:09 UTC
    assert welcome["last_open"] > welcome["first_open"] > welcome["sent"]


def test_staff_see_the_card_and_a_client_does_not(env, monkeypatch):
    monkeypatch.setattr(email_activity, "_get_events", lambda email, days: SAMPLE)
    email_activity._cache.clear()
    r = env.client.get("/staff/customers/u1/emails")
    assert r.status_code in (302, 303, 307)                                    # the stand-in user is a client
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    staff = {**dict(env.db.get_user("s1")), "client_scope_id": "s1"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: staff)
    page = env.client.get("/staff/customers/u1/emails").text
    assert "Delivered, not opened yet" in page and "Opened and clicked" in page and "Bounced" in page
    assert "Last visit to Kauli" in page and "2 times" in page
    assert env.client.get("/staff/customers/s1/emails").status_code == 404     # only customers have one


def test_it_says_so_when_the_provider_cannot_be_asked(env, monkeypatch):
    monkeypatch.setattr(email_activity, "_get_events", lambda email, days: None)
    email_activity._cache.clear()
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    staff = {**dict(env.db.get_user("s1")), "client_scope_id": "s1"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: staff)
    page = env.client.get("/staff/customers/u1/emails").text
    assert "not available right now" in page


def test_the_card_is_on_the_customer_page_the_order_page_and_the_signup_analysis(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    staff = {**dict(env.db.get_user("s1")), "client_scope_id": "s1"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: staff)
    assert 'data-email-activity="u1"' in env.client.get("/staff/customers/u1").text
    assert 'data-email-activity="u1"' in env.client.get(f"/staff/orders/{order['id']}").text
    assert "Did they open our emails?" in env.client.get("/staff/customers/analysis?partial=1").text
