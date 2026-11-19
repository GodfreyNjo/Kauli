"""Staff views of customer files are logged; voice-cloning consent goes to the event log; YouTube tokens are sealed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import access_audit, token_vault  # noqa: E402


def test_which_paths_count_as_opening_a_customers_files():
    assert access_audit.what("/staff/orders/0123456789") == ("0123456789", "order page")
    assert access_audit.what("/staff/orders/0123456789/editor") == ("0123456789", "editor")
    assert access_audit.what("/staff/orders/0123456789/source-audio") == ("0123456789", "source audio")
    assert access_audit.what("/account/orders/0123456789/download/docx") == ("0123456789", "download")
    assert access_audit.what("/staff/orders") is None and access_audit.what("/account/home") is None


def _events(env, kind):
    return [dict(r) for r in env.db.list_security_events(kind=kind)]


def test_a_staff_member_opening_an_order_is_logged_once_per_window(env, wav_bytes, monkeypatch):
    order = env.order_from(env.place(wav_bytes))
    staff = {**dict(env.db.get_user("u1")), "role": "staff", "email": "ed@kauli.test", "is_admin": 1,
             "client_scope_id": "u1"}
    monkeypatch.setattr(env.app, "current_user", lambda request: staff)
    monkeypatch.setattr(access_audit, "_seen", {})
    for _ in range(3):
        env.client.get(f"/staff/orders/{order['id']}")
    rows = _events(env, "staff_viewed_order")
    assert len(rows) == 1 and order["id"] in rows[0]["detail"] and rows[0]["email"] == "ed@kauli.test"


def test_a_customer_opening_their_own_order_is_not_a_staff_view(env, wav_bytes, monkeypatch):
    order = env.order_from(env.place(wav_bytes))
    monkeypatch.setattr(access_audit, "_seen", {})
    env.client.get(f"/account/orders/{order['id']}")
    assert _events(env, "staff_viewed_order") == []


def test_consent_is_kept_on_the_order_and_in_the_event_log(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))

    class Req:
        client = type("C", (), {"host": "203.0.113.9"})()
        headers = {"user-agent": "test-agent"}
    access_audit.consent(order["id"], Req())
    assert env.db.get_order(order["id"])["voice_clone_consent_given_at"]
    rows = _events(env, "voice_clone_consent")
    assert len(rows) == 1 and rows[0]["ip_address"] == "203.0.113.9" and "agreed" in rows[0]["detail"]


def test_tokens_are_sealed_and_old_plain_ones_still_read(monkeypatch):
    monkeypatch.setenv("KAULI_SESSION_SECRET", "test-secret")
    monkeypatch.delenv("KAULI_TOKEN_KEY", raising=False)
    sealed = token_vault.seal("ya29.secret-token")
    assert sealed.startswith(token_vault.PREFIX) and "secret-token" not in sealed
    assert token_vault.open_(sealed) == "ya29.secret-token"
    assert token_vault.open_("ya29.plain-old") == "ya29.plain-old"          # written before sealing existed
    assert token_vault.seal(sealed) == sealed                                # never sealed twice
    monkeypatch.setenv("KAULI_SESSION_SECRET", "a-different-secret")
    assert token_vault.open_(sealed) is None                                 # a changed key means reconnect


def test_existing_plain_youtube_tokens_are_sealed_at_start(env, monkeypatch):
    monkeypatch.setenv("KAULI_SESSION_SECRET", "test-secret")
    env.db.save_youtube_connection("u1", "ch", "My channel", "plain-access", "plain-refresh", 9e9)
    assert token_vault.migrate_youtube() == 1
    row = env.db.get_youtube_connection("u1")
    assert row["access_token"].startswith(token_vault.PREFIX) and row["refresh_token"].startswith(token_vault.PREFIX)
    assert token_vault.open_(row["refresh_token"]) == "plain-refresh"
    assert token_vault.migrate_youtube() == 0
