"""An address that does not exist shows a page with the menu and a way on; API callers still get JSON."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401


def test_a_browser_gets_a_real_page(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    r = env.client.get("/no-such-page-here")
    assert r.status_code == 404 and r.headers["content-type"].startswith("text/html")
    assert "We can't find that page" in r.text and 'href="/pricing"' in r.text and "noindex" in r.text


def test_api_and_fetch_callers_still_get_json(env):
    r = env.client.get("/api/no-such-thing")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    r = env.client.get("/no-such-page-here", headers={"Accept": "application/json"})
    assert r.status_code == 404 and r.json()["detail"] == "Not Found"


def test_other_errors_keep_their_own_answer(env):
    r = env.client.post("/no-such-page-here")
    assert r.status_code in (404, 405) and "We can't find that page" not in r.text
