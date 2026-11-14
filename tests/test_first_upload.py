"""The first-upload reminder: about 3 days after joining, nothing uploaded, once only, never to someone who
unsubscribed. And the sign-up tips box reaching Google and email-link sign-ups."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import lifecycle, mailer  # noqa: E402

HOUR = 3600
BASE = "https://kauli.test"


def _mail(monkeypatch):
    sent = []

    def fake(to, subject, html, text=None, **k):
        sent.append({"to": to, "subject": subject, "html": html, "text": text or "", **k})
        return True, "ok"

    monkeypatch.setattr(mailer, "email_configured", lambda: True)
    monkeypatch.setattr(mailer, "send_email", fake)
    return sent


def _signup(env, uid, hours_ago, **cols):
    env.db.get_or_create_user(uid, f"{uid}@example.com", "client")
    sets = {"created_at": time.time() - hours_ago * HOUR, **cols}
    conn = env.db.get_conn()
    marks = ", ".join(k + " = ?" for k in sets)
    conn.execute(f"UPDATE users SET {marks} WHERE id = ?", (*sets.values(), uid))
    conn.commit()
    conn.close()
    return env.db.get_user(uid)


def _unsubscribed_cols():
    return {"marketing_consent": 0, "marketing_consent_at": time.time()}


def _ids():
    return {u["id"] for u in lifecycle.first_upload_candidates()}


def _park_u1(env):
    """The fixture's own client is brand new, so it is not due."""
    conn = env.db.get_conn()
    conn.execute("UPDATE users SET created_at = ? WHERE id = 'u1'", (time.time(),))
    conn.commit()
    conn.close()


def test_only_sign_ups_with_no_upload_who_may_be_emailed_are_chosen(env, wav_bytes):
    _park_u1(env)
    _signup(env, "due", 80)
    _signup(env, "toonew", 30)
    _signup(env, "never_asked", 80, marketing_consent=0, marketing_consent_at=None)     # never asked: still reminded
    _signup(env, "unsub", 80, **_unsubscribed_cols())
    _signup(env, "internal", 80, is_internal=1)
    _signup(env, "guest", 80, is_guest=1)
    _signup(env, "closed", 80, account_status="closed")
    _signup(env, "uploaded", 80)
    order = env.order_from(env.place(wav_bytes))                                         # a real upload, handed over
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET client_id = 'uploaded' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    assert _ids() == {"due", "never_asked"}
    assert lifecycle.first_upload_skip_reason(env.db.get_user("unsub")) == "unsubscribed"


def test_the_reminder_goes_once_from_customer_success_with_a_way_to_stop_and_is_logged(env, monkeypatch):
    sent = _mail(monkeypatch)
    _park_u1(env)
    u = _signup(env, "due", 80)
    assert lifecycle.send_first_upload(u, BASE) is True
    m = sent[0]
    assert m["to"] == "due@example.com" and m["subject"] == "Still thinking it over?"
    assert m["sender_name"] == "Kauli Customer Success"
    assert "/unsubscribe/due" in m["html"] and "/unsubscribe/due" in m["text"] and "Stop these emails" in m["html"]
    assert env.db.has_onboarding_message("due", "inactivity_nudge")
    assert env.db.get_user("due")["onboarding_status"] == "nudged"
    assert "First-upload reminder emailed" in env.db.get_user("due")["staff_notes"]
    assert lifecycle.send_first_upload(env.db.get_user("due"), BASE) is False and len(sent) == 1     # never twice
    assert lifecycle.send_first_upload(_signup(env, "unsub", 80, **_unsubscribed_cols())) is False
    assert len(sent) == 1


def test_the_hourly_sweep_follows_the_staff_switch(env, monkeypatch):
    sent = _mail(monkeypatch)
    _park_u1(env)
    _signup(env, "due", 80)
    assert lifecycle.enabled("first_upload") is True            # it ran before it had a switch: it stays on
    env.db.set_flag("lifecycle_first_upload", "0")
    assert lifecycle.sweep_first_upload(BASE) == 0 and sent == []
    env.db.set_flag("lifecycle_first_upload", "1")
    assert lifecycle.sweep_first_upload(BASE) == 1 and lifecycle.sweep_first_upload(BASE) == 0
    assert [m["to"] for m in sent] == ["due@example.com"]


def test_staff_see_who_is_due_and_can_send_a_sample_or_everyone_due(env, monkeypatch):
    sent = _mail(monkeypatch)
    _park_u1(env)
    _signup(env, "due", 80)
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    staff = lambda request: {**dict(env.db.get_user("s1")), "client_scope_id": "s1"}  # noqa: E731
    env.monkeypatch.setattr(env.app, "current_user", staff)
    page = env.client.get("/staff/lifecycle").text
    assert "First-upload reminder" in page and "Due now: <strong>1</strong>" in page and "due@example.com" in page
    env.client.post("/staff/lifecycle/test", data={"kind": "first_upload"})
    assert sent[-1]["to"] == "staff@example.com" and sent[-1]["subject"] == "Still thinking it over?"
    assert "Stop these emails" in sent[-1]["html"]
    r = env.client.post("/staff/lifecycle/send-due", data={"kind": "first_upload"}, follow_redirects=False)
    assert "Sent+1" in r.headers["location"] or "Sent%201" in r.headers["location"]
    assert sent[-1]["to"] == "due@example.com"


def _fake_oauth(env, monkeypatch, email):
    session = SimpleNamespace(user=SimpleNamespace(id=f"id-{email}", email=email))
    monkeypatch.setattr(env.app.supabase_auth, "complete_oauth_session", lambda a, r: (session, None))


def _finish(env, via=""):
    data = {"access_token": "a", "refresh_token": "r", "next": "", "via": via}
    return env.client.post("/auth/google/callback", data=data, follow_redirects=False)


def test_the_tips_box_sits_above_all_three_ways_in_and_starts_unticked(env):
    page = env.client.get("/login?mode=signup").text
    box = page.index('id="signup-marketing"')
    assert box < page.index('id="signup-google"') < page.index('id="signup-form"')
    assert 'form="signup-form"' in page[box - 80:box + 200]
    assert "checked" not in page[box:box + 220].split("</label>")[0]


def test_ticking_the_box_before_google_opts_a_new_account_in_and_leaving_it_unticked_does_not(env, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://supabase.test")
    _fake_oauth(env, monkeypatch, "ticked@example.com")
    assert env.client.get("/login/google?next=&mc=1", follow_redirects=False).status_code == 303
    assert _finish(env).status_code == 303
    u = env.db.get_user("id-ticked@example.com")
    assert u["marketing_consent"] == 1 and u["marketing_consent_at"]
    _fake_oauth(env, monkeypatch, "plain@example.com")
    env.client.get("/login/google?next=", follow_redirects=False)
    _finish(env)
    p = env.db.get_user("id-plain@example.com")
    assert p["marketing_consent"] == 0 and p["marketing_consent_at"] is None      # never asked, not "unsubscribed"


def test_an_email_link_carries_the_box_only_to_the_same_browser_and_address(env, monkeypatch):
    monkeypatch.setattr(env.app.supabase_auth, "send_magic_link", lambda email, redirect_to: None)
    env.client.post("/login/magic", data={"email": "magic@example.com", "marketing_consent": "1"})
    _fake_oauth(env, monkeypatch, "someone.else@example.com")                      # opened by a different address
    _finish(env, via="magic")
    assert env.db.get_user("id-someone.else@example.com")["marketing_consent"] == 0
    env.client.post("/login/magic", data={"email": "magic@example.com", "marketing_consent": "1"})
    _fake_oauth(env, monkeypatch, "magic@example.com")
    _finish(env, via="magic")
    assert env.db.get_user("id-magic@example.com")["marketing_consent"] == 1


def test_signing_in_again_never_changes_an_existing_accounts_choice(env, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://supabase.test")
    env.db.get_or_create_user("id-old@example.com", "old@example.com", "client")
    _fake_oauth(env, monkeypatch, "old@example.com")
    env.client.get("/login/google?next=&mc=1", follow_redirects=False)
    _finish(env)
    assert env.db.get_user("id-old@example.com")["marketing_consent"] == 0
