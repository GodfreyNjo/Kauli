"""Customers are called by their real name, not the start of their email address: Google's name is kept at sign-in,
and an account with only its email handle sees a small "Account name" box on Home."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import user_names  # noqa: E402


def _session(meta):
    return SimpleNamespace(user=SimpleNamespace(user_metadata=meta))


def test_the_sign_in_name_is_read_and_handles_are_spotted():
    assert user_names.name_from_auth(_session({"full_name": "Jane Wanjiru"})) == "Jane Wanjiru"
    assert user_names.name_from_auth(_session({"name": "Ali"})) == "Ali"
    assert user_names.name_from_auth(_session({"full_name": "jane@example.com"})) == ""
    assert user_names.name_from_auth(_session({})) == ""
    assert user_names.is_handle("client", "client@example.com") and user_names.is_handle("", "a@b.co")
    assert not user_names.is_handle("Jane", "client@example.com")


def test_google_name_replaces_a_handle_but_never_a_typed_name(env):
    user_names.adopt_auth_name("u1", "client@example.com", _session({"full_name": "Jane Wanjiru"}))
    assert env.db.get_user("u1")["display_name"] == "Jane Wanjiru"
    user_names.adopt_auth_name("u1", "client@example.com", _session({"full_name": "Someone Else"}))
    assert env.db.get_user("u1")["display_name"] == "Jane Wanjiru"


def test_home_asks_for_the_account_name_until_one_is_saved(env):
    home = env.client.get("/account/home").text
    assert 'action="/account/name"' in home and "Account name" in home and 'data-notice="name"' in home
    r = env.client.post("/account/name", data={"name": "  Jane   Wanjiru "}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/account/home"
    assert env.db.get_user("u1")["display_name"] == "Jane Wanjiru"
    home = env.client.get("/account/home").text
    assert 'action="/account/name"' not in home and "Jane" in home


def test_an_email_is_not_accepted_as_a_name(env):
    env.client.post("/account/name", data={"name": "x@example.com"}, follow_redirects=False)
    assert env.db.get_user("u1")["display_name"] == "client"
