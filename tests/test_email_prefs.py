"""Unsubscribing: the link, the one-click header, the page, resubscribing only with the signed token."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401


def _consent(env, user_id="u1"):
    return bool(env.db.get_user(user_id)["marketing_consent"])


def test_opening_the_link_only_asks_so_a_mail_scanner_cannot_unsubscribe_anyone(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    env.db.set_marketing_consent("u1", True, "1.2.3.4")
    page = env.client.get("/unsubscribe/u1")
    assert page.status_code == 200 and "Unsubscribe from Kauli emails?" in page.text
    assert 'name="confirm" value="1"' in page.text and _consent(env) and page.headers["x-robots-tag"] == "noindex"


def test_the_button_unsubscribes_without_logging_in(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    env.db.set_marketing_consent("u1", True, "1.2.3.4")
    page = env.client.post("/unsubscribe/u1", data={"confirm": "1"})
    assert page.status_code == 200 and "You&rsquo;re unsubscribed" in page.text and "Resubscribe" in page.text
    assert "Order updates, receipts and security notices" in page.text
    assert not _consent(env) and page.headers["x-robots-tag"] == "noindex"


def test_an_unknown_account_gets_a_helpful_page_not_an_error(env):
    r = env.client.get("/unsubscribe/nobody")
    assert r.status_code == 200 and "could not find that account" in r.text and "hello@kauli-forgemedia.com" in r.text


def test_the_mailbox_one_click_post_unsubscribes(env):
    env.db.set_marketing_consent("u1", True, None)
    r = env.client.post("/unsubscribe/u1", data={"List-Unsubscribe": "One-Click"})
    assert r.status_code == 200 and not _consent(env)


def test_resubscribe_needs_the_signed_token_from_the_page(env):
    from webapp import email_prefs
    env.db.set_marketing_consent("u1", False, None)
    assert "could not do that" in env.client.post("/resubscribe/u1", data={"t": "forged"}).text
    assert not _consent(env)
    other = email_prefs.token("someone-else")                      # a token for another account does not work either
    env.client.post("/resubscribe/u1", data={"t": other})
    assert not _consent(env)
    page = env.client.post("/unsubscribe/u1", data={"confirm": "1"}).text
    token = page.split('name="t" value="')[1].split('"')[0]
    assert "Welcome back" in env.client.post("/resubscribe/u1", data={"t": token}).text and _consent(env)


def test_marketing_mail_carries_list_unsubscribe_headers_and_order_mail_does_not(env, monkeypatch):
    from webapp import mailer
    sent = []
    monkeypatch.setattr(mailer, "send_email", lambda *a, **k: sent.append(k) or (True, "ok"))
    mailer.send_as("marketing", "client@example.com", "Tips", "<p>x</p>")
    mailer.send_as("orders", "client@example.com", "Your order", "<p>x</p>")
    mailer.send_as("marketing", "stranger@nowhere.test", "Tips", "<p>x</p>")
    headers = sent[0]["headers"]
    assert headers["List-Unsubscribe"].startswith("<https://") and "/unsubscribe/u1>" in headers["List-Unsubscribe"]
    assert "mailto:hello@kauli-forgemedia.com" in headers["List-Unsubscribe"]
    assert headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert "headers" not in sent[1]                                        # order mail is not something to opt out of
    assert not sent[2].get("headers")                                      # not a Kauli account: nothing to point at


def test_the_brevo_payload_includes_the_headers_only_when_given():
    from webapp import mailer
    import os
    os.environ.setdefault("BREVO_FROM_EMAIL", "hello@kauli-forgemedia.com")
    plain = mailer._payload("a@b.co", "S", "<p>h</p>", None, None, "Kauli", None)
    assert "headers" not in plain and "tags" not in plain and "textContent" not in plain
    full = mailer._payload("a@b.co", "S", "<p>h</p>", "t", ["x"], "Kauli", {"List-Unsubscribe": "<u>"})
    assert full["headers"] == {"List-Unsubscribe": "<u>"} and full["tags"] == ["x"] and full["textContent"] == "t"
