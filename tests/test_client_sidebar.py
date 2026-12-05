"""The customer menu: a few places, like the leading caption services (Home, Orders, Integrations / Get Help, Settings), and
nothing that used to be reachable is lost: Attention, Meetings and Notes sit under Orders; Workspace, Billing, Analytics,
Vocabulary and Rewards under Settings; Learn is in the account menu and on the help page."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401


def _nav(html: str) -> str:
    return html.split('<nav class="sidebar-nav"')[1].split("</nav>")[0]


def test_the_customer_menu_follows_the_design_and_keeps_every_page_reachable(env):
    nav = _nav(env.client.get("/account/home").text)
    top = re.findall(r'<a href="([^"]+)"', re.sub(r'<div class="nav-sub">.*?</div>', '', nav, flags=re.S))
    assert top == (["/account/home", "/account", "/account/integrations", "/help", "/settings"]), top
    for href in ("/account/home", "/account", "/account/pending", "/account/notes", "/account/billing", "/account/analytics", "/account/workspace",
                 "/account/vocabulary", "/account/integrations", "/account/rewards", "/help", "/settings"):
        assert f'href="{href}"' in nav, href
    assert 'href="/account/resources"' in env.client.get("/account/home").text.split('id="account-menu-panel"')[1]


def test_the_page_you_are_on_is_marked_and_there_is_no_files_tab(env):
    nav = _nav(env.client.get("/account/notes").text)
    assert 'href="/account/notes" class="active"' in nav
    assert 'href="/account/files"' not in nav                                      # every file is on its order
    old = env.client.get("/account/files")
    assert old.status_code == 301 and old.headers["location"] == "/account"       # old links land on Orders


def test_customers_get_the_navy_menu_and_staff_still_do(env):
    page = env.client.get("/account/home").text
    assert "staff-ui client-ui" in page


def test_one_theme_for_every_signed_in_page_and_it_follows_other_open_tabs(env):
    """The saved light/dark choice applies on every page; with none saved every page is light (not whatever the page was written with)."""
    for path in ("/account/home", "/account", "/account/billing", "/account/notes", "/help", "/settings"):
        page = env.client.get(path).text
        assert 'data-theme="light"' in page.split("<title>")[0], path
        assert 't === "dark" ? "dark" : "light"' in page and 'ev.key !== "kauli_theme"' in page, path
    css = (Path(__file__).parent.parent / "webapp" / "static" / "style.css").read_text(encoding="utf-8")
    for rule in ('html[data-theme="dark"] .hub-top h1', 'html[data-theme="dark"] .m-faq-item', 'html[data-theme="dark"] .src-card'):
        assert rule in css, rule


def test_the_account_menu_for_a_customer_has_no_role_a_dark_mode_switch_and_one_language_row(env):
    page = env.client.get("/account/home").text
    menu = page.split('id="account-menu-panel"')[1].split("</header>")[0]
    assert 'class="user-role"' not in menu      # the word Client is not shown to a customer
    assert 'role="switch"' in menu and 'class="am-switch"' in menu and "Dark mode" not in menu.split("am-switch")[0] or "theme-toggle-label" in menu
    row = menu.split('<details class="lang-menu">')[1].split("</details>")[0]
    assert '<span class="lang-menu-v">English</span>' in row                        # the language in use, by its own name
    for code in ("en", "es", "zh", "ar", "fr", "pt", "de", "hi", "ja", "ko", "sw"):
        assert f'href="/lang/{code}?next=' in row, code
    assert "lang-flag" not in menu and "Sign out" in menu



def test_the_home_tab_has_a_clickable_integrations_card_for_customers_and_staff(env):
    home = env.client.get("/account/home").text
    card = home.split('id="home-integrations"')[1].split("</a>")[0]
    assert 'href="/account/integrations"' in home.split('id="home-integrations"')[0][-80:] and "Connect tools" in card
    from webapp import ui_text
    for lang, catalog in ui_text.CATALOG.items():                                        # every language has the words
        assert catalog.get("act_int_t") and catalog.get("act_int_s"), lang
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    env.monkeypatch.setattr(env.app, "current_user", lambda request: {**dict(env.db.get_user("s1")), "client_scope_id": "s1"})
    staff_home = env.client.get("/staff").text
    assert 'href="/staff/integrations" id="home-integrations"' in staff_home and "Send your alerts to Slack, Teams or a webhook" in staff_home
