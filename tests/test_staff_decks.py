"""Staff > Resources lists the slide decks on this server and lets only staff download them, by name only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import staff_decks  # noqa: E402


def _decks(tmp_path, monkeypatch):
    monkeypatch.setattr(staff_decks, "DECK_DIR", tmp_path)
    (tmp_path / "Kauli-for-customers.pptx").write_bytes(b"PK\x03\x04 deck")
    (tmp_path / "Kauli-for-customers.pdf").write_bytes(b"%PDF-1.7 deck")
    (tmp_path / "secret.db").write_bytes(b"not a deck")


def _as(env, role):
    user = {**dict(env.db.get_user("u1")), "role": role, "client_scope_id": "u1", "is_admin": 0}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: user)


def test_staff_see_the_decks_that_are_on_the_server(env, tmp_path, monkeypatch):
    _decks(tmp_path, monkeypatch)
    _as(env, "staff")
    html = env.client.get("/staff/resources").text
    assert "Slide decks" in html and "Kauli for customers" in html
    assert "/staff/resources/decks/customers.pptx" in html and "/staff/resources/decks/customers.pdf" in html
    assert "Investor overview" not in html                               # not uploaded here, so not listed


def test_staff_can_download_both_formats(env, tmp_path, monkeypatch):
    _decks(tmp_path, monkeypatch)
    _as(env, "staff")
    r = env.client.get("/staff/resources/decks/customers.pptx")
    assert r.status_code == 200 and r.content.startswith(b"PK")
    assert "Kauli-for-customers.pptx" in r.headers["content-disposition"]
    assert env.client.get("/staff/resources/decks/customers.pdf").content.startswith(b"%PDF")


def test_customers_and_visitors_cannot_download(env, tmp_path, monkeypatch):
    _decks(tmp_path, monkeypatch)
    _as(env, "client")
    r = env.client.get("/staff/resources/decks/customers.pptx", follow_redirects=False)
    assert r.status_code in (302, 303, 307) and "/login" in r.headers["location"]


def test_only_listed_decks_and_formats_are_served(env, tmp_path, monkeypatch):
    _decks(tmp_path, monkeypatch)
    _as(env, "staff")
    for path in ("/staff/resources/decks/secret.db", "/staff/resources/decks/customers.docx",
                 "/staff/resources/decks/investors.pptx", "/staff/resources/decks/..%2Fsecret.pdf"):
        assert env.client.get(path).status_code == 404, path
