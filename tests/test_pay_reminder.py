"""The payment reminder: an order placed and not paid gets one honest email with a link straight to payment.

One more follows later. Never to staff, test, guest, closed or unsubscribed accounts, never about an old order, never
twice in a row, and never while the person is at the payment page.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import auth_messages, lifecycle, mailer, pay_reminder  # noqa: E402

HOUR, DAY = 3600, 86400


def _mail(monkeypatch):
    sent = []

    def fake(to, subject, html, text=None, **k):
        sent.append({"to": to, "subject": subject, "html": html, "text": text or ""})
        return True, "ok"

    monkeypatch.setattr(mailer, "email_configured", lambda: True)
    monkeypatch.setattr(mailer, "send_email", fake)
    return sent


def _customer(env, uid, **cols):
    env.db.get_or_create_user(uid, f"{uid}@example.com", "client")
    if cols:
        conn = env.db.get_conn()
        conn.execute("UPDATE users SET " + ", ".join(k + " = ?" for k in cols) + " WHERE id = ?", (*cols.values(), uid))
        conn.commit()
        conn.close()
    return uid


def _unpaid(env, uid, hours_ago, cost=4.2, status="pending_payment", name="Interview.mp3"):
    oid = f"o-{uid}-{int(hours_ago * 10)}-{status[:3]}"
    env.db.create_order(oid, uid, name, "/tmp/x.wav", "sw", "en", "free", "stub", "stub", "stub", "/tmp/out")
    env.db.set_order_billing(oid, "transcribe", 10.0, cost, review_tier="ai")
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = ?, created_at = ? WHERE id = ?",
                 (status, time.time() - hours_ago * HOUR, oid))
    conn.commit()
    conn.close()
    return oid


def _remind(env, uid, days_ago):
    conn = env.db.get_conn()
    conn.execute("INSERT INTO engagement_messages (id, user_id, kind, sent_at) VALUES (?, ?, 'pay_reminder', ?)",
                 (f"m-{uid}-{days_ago}", uid, time.time() - days_ago * DAY))
    conn.commit()
    conn.close()


def _due(env):
    return {c["user"]["id"] for c in pay_reminder.candidates()}


def test_only_real_customers_with_a_recent_unpaid_order_are_chosen(env):
    for uid in ("due", "toonew", "tooold", "paid", "free", "unsub", "internal", "guest", "closed"):
        _customer(env, uid)
    _unpaid(env, "due", 5)
    _unpaid(env, "toonew", 1)
    _unpaid(env, "tooold", 6 * 24)
    _unpaid(env, "paid", 5, status="ready_for_delivery")
    _unpaid(env, "free", 5, cost=0.0)
    for uid, cols in (("unsub", {"marketing_consent": 0, "marketing_consent_at": time.time()}),
                      ("internal", {"is_internal": 1}), ("guest", {"is_guest": 1}),
                      ("closed", {"account_status": "closed"})):
        _customer(env, uid, **cols)
        _unpaid(env, uid, 5)
    assert _due(env) == {"due"}


def test_not_while_they_are_at_the_payment_page_and_not_twice_in_a_row(env):
    for uid in ("checkout", "just_sent", "second", "done"):
        _customer(env, uid)
        _unpaid(env, uid, 30)
    conn = env.db.get_conn()
    conn.execute("INSERT INTO payments (id, user_id, status, amount_usd, provider, plan, currency, created_at) "
                 "VALUES ('p1', 'checkout', 'pending', 4.2, 'paystack', 'order', 'USD', ?)", (time.time() - 1 * HOUR,))
    conn.commit()
    conn.close()
    _remind(env, "just_sent", 1)
    _remind(env, "second", 3)
    _remind(env, "done", 3)
    _remind(env, "done", 2.5)
    assert _due(env) == {"second"}                  # a second reminder after the gap; never a third


def test_one_email_per_customer_for_their_newest_order_with_a_link_to_pay(env, monkeypatch):
    sent = _mail(monkeypatch)
    _customer(env, "multi")
    _unpaid(env, "multi", 50, name="Older.mp3")
    newest = _unpaid(env, "multi", 6, name="Newest.mp3", cost=7.5)
    [c] = pay_reminder.candidates()
    assert c["order"]["id"] == newest
    assert pay_reminder.send(c, "https://kauli.test") is True
    [m] = sent
    assert m["to"] == "multi@example.com" and "Newest.mp3" in m["text"] and "$7.50" in m["text"]
    assert f"https://kauli.test/account/orders/{newest}/pay" in m["text"]
    assert "https://kauli.test/unsubscribe/multi" in m["html"]
    assert _due(env) == set()                        # remembered: not sent again at once
    notes = env.db.get_user("multi")["staff_notes"] or ""
    assert "Payment reminder emailed" in notes


def test_the_words_make_no_offer_and_no_pressure(env):
    text = " ".join(pay_reminder.lines_for({"original_filename": "A.mp3", "cost_usd": 3}))
    low = text.lower()
    assert "reply to this email" in low and "$3.00" in text
    for word in ("discount", "% off", "coupon", "hurry", "last chance", "expires", "limited time"):
        assert word not in low


def test_nothing_is_recorded_when_email_is_not_set_up_and_the_switch_is_respected(env, monkeypatch):
    _customer(env, "quiet")
    _unpaid(env, "quiet", 5)
    monkeypatch.setattr(mailer, "email_configured", lambda: False)
    [c] = pay_reminder.candidates()
    assert pay_reminder.send(c) is False and _due(env) == {"quiet"}
    sent = _mail(monkeypatch)
    env.db.set_flag("lifecycle_pay_reminder", "0")
    assert pay_reminder.sweep("https://kauli.test") == 0 and not sent
    env.db.set_flag("lifecycle_pay_reminder", "1")
    assert pay_reminder.sweep("https://kauli.test") == 1 and len(sent) == 1


def test_it_is_a_staff_switch_that_defaults_on():
    title, _text, default = lifecycle.AUTOMATIONS["pay_reminder"]
    assert title == "Payment reminders" and default is True


def test_failed_sign_in_messages_say_what_to_do_next():
    assert "Continue with Google" in auth_messages.friendly("Invalid login credentials")
    assert "Email me a sign-in link" in auth_messages.friendly("Email not confirmed")
    assert auth_messages.friendly("Something else went wrong") == "Something else went wrong"
    assert auth_messages.friendly(None) == auth_messages.WRONG
    assert "you are in without a password" in auth_messages.CREATED.format(email="a@b.co")


def test_the_home_page_card_for_an_unpaid_order_goes_straight_to_payment(env):
    from webapp import engagement
    _customer(env, "returning")
    _unpaid(env, "returning", 2, cost=9.0, name="Sermon.mp3")
    card = engagement.next_step("returning")
    assert card["state"] == "waiting_to_pay" and card["cta"] == "Pay now" and "$9.00" in card["text"]
    assert card["url"].endswith("/pay") and "Sermon.mp3" in card["text"]
    _customer(env, "settled")
    assert engagement.waiting_to_pay("settled") is None
