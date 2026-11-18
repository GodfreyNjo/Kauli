"""Sign in and sign up fit one screen: a compact card, the link switch beside the button, the facts on one line."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401

CSS = Path(__file__).parent.parent / "webapp" / "static" / "style.css"
FALLBACK = '<noscript><button type="submit" class="secondary auth-magic-btn" formaction="/login/magic"'


def _page(env, path="/login"):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    return env.client.get(path).text


def test_both_forms_have_the_link_switch_beside_their_button_and_a_plain_fallback(env):
    page = _page(env)
    signin = page.split('id="panel-signin"')[1].split('id="panel-signup"')[0]
    signup = page.split('id="panel-signup"')[1]
    for panel in (signin, signup):
        assert panel.count('class="auth-magic-toggle"') == 1 and 'class="auth-actions"' in panel
        assert 'data-magic="Email me the link"' in panel and FALLBACK in panel
        assert "Get a link that signs you in once" in panel
    assert 'data-label="Sign in"' in signin and 'data-label="Create free account"' in signup


def test_the_card_has_no_tabs_or_bottom_switch_and_the_other_form_is_one_link_away(env):
    page = _page(env)
    signin = page.split('id="panel-signin"')[1].split('id="panel-signup"')[0]
    assert 'class="auth-newhere"' in signin and 'data-show="panel-signup"' in signin
    assert 'class="auth-switch"' not in page
    assert 'data-show="panel-signin"' in page.split('id="panel-signup"')[1]


def test_the_page_is_one_screen_on_a_computer_and_the_facts_sit_on_one_line(env):
    css = CSS.read_text(encoding="utf-8")
    assert ".auth-shell--welcome { height: 100vh; height: 100dvh; min-height: 0; overflow: hidden; }" in css
    page = _page(env)
    assert 'class="auth-showcase auth-showcase--facts"' in page and page.count('class="auth-facts"') == 1
    assert "window.kpFitCard" in page                                            # the card scales to the window height


def test_the_magic_link_endpoint_still_works_for_the_switch(env, monkeypatch):
    sent = []
    monkeypatch.setattr(env.app.supabase_auth, "send_magic_link", lambda email, redirect_to: sent.append(email))
    reply = env.client.post("/login/magic", data={"email": "switch@example.com", "next": "/account"})
    assert reply.status_code == 200 and "sign-in link is on its way" in reply.text
    assert sent == ["switch@example.com"]
