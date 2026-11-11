"""The order form remembers the last order's choices in a cookie; clearing cookies resets everything."""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import order_memory  # noqa: E402

STATIC = Path(__file__).parent.parent / "webapp" / "static"
TEMPLATES = Path(__file__).parent.parent / "webapp" / "templates"


def _remember(env, **data):
    """Put a preferences cookie on the test browser, as the order form would after an order."""
    data.setdefault("o", order_memory.owner(env.db.get_user("u1")))
    env.client.cookies.set(order_memory.COOKIE, quote(json.dumps(data)), path="/account")


def _selected(page, field):
    block = re.search(rf'<select name="{field}"[^>]*>.*?</select>', page, re.S).group(0)
    return re.findall(r'<option value="([^"]+)"\s+selected', block)


def _checked(page, name):
    return re.findall(rf'<input type="radio" name="{name}" value="([^"]+)"[^>]*?checked', page, re.S)


def test_without_a_cookie_everything_is_the_default_and_nothing_is_said(env):
    page = env.client.get("/account").text
    assert "Your choices from last time" not in page
    assert _checked(page, "service_level") == ["transcribe"] and _checked(page, "review_tier") == ["ai"]


def test_the_form_starts_on_what_was_chosen_last_time_and_says_so(env):
    _remember(env, s="en", t="sw", v="translate")
    page = env.client.get("/account").text
    assert _selected(page, "source_lang") == ["en"] and _selected(page, "target_lang") == ["sw"]
    assert _checked(page, "service_level") == ["translate"]
    assert "Your choices from last time are filled in" in page and 'id="prefs-reset"' in page


def test_clearing_the_cookie_puts_everything_back(env):
    _remember(env, s="en", t="sw", v="dub")
    assert _checked(env.client.get("/account").text, "service_level") == ["dub"]
    env.client.cookies.clear()                                         # what "clear cookies" does
    page = env.client.get("/account").text
    assert _checked(page, "service_level") == ["transcribe"] and "Your choices from last time" not in page


def test_what_the_account_settings_say_beats_the_cookie(env):
    _remember(env, s="en", t="sw", v="translate")
    conn = env.db.get_conn()
    conn.execute("UPDATE users SET default_source_lang = 'sw', default_target_lang = 'en', "
                 "default_service_level = 'dub' WHERE id = 'u1'")
    conn.commit()
    conn.close()
    page = env.client.get("/account").text
    assert _selected(page, "source_lang") == ["sw"] and _checked(page, "service_level") == ["dub"]


def test_a_cookie_left_by_another_account_on_the_same_browser_is_ignored(env):
    _remember(env, o="someone-else", s="en", t="sw", v="dub")
    page = env.client.get("/account").text
    assert _checked(page, "service_level") == ["transcribe"] and "Your choices from last time" not in page


def test_nothing_in_the_cookie_is_trusted(env):
    junk_cookies = (
        {"s": "klingon", "t": "../../etc", "v": "free-everything", "h": ["human", "human", "<b>"], "vb": "x\"y"},
        {"s": ["en"], "t": {"a": 1}, "v": None, "h": "human", "sp": "yes"},
    )
    for junk in junk_cookies:
        _remember(env, **junk)
        page = env.client.get("/account").text                          # never an error page
        assert _checked(page, "service_level") == ["transcribe"]
        assert "klingon" not in page and "free-everything" not in page
    env.client.cookies.set(order_memory.COOKIE, "{not json", path="/account")
    assert env.client.get("/account").status_code == 200
    env.client.cookies.set(order_memory.COOKIE, quote(json.dumps({"o": "x", "pad": "a" * 5000})), path="/account")
    assert env.client.get("/account").status_code == 200


def test_human_review_is_remembered_only_after_it_was_chosen_twice_in_a_row(env):
    for history, expected in ((["ai", "human"], "ai"), (["human"], "ai"), (["human", "human"], "human")):
        _remember(env, s="en", t="same", v="transcribe", h=history)
        assert _checked(env.client.get("/account").text, "review_tier") == [expected], history


def test_speaker_labels_and_the_style_come_back_but_money_extras_never_do(env):
    _remember(env, s="en", t="same", v="transcribe", sp=1, vb="verbatim", rush=1, addon_video_deliverables=1)
    page = env.client.get("/account").text
    assert re.search(r'name="instr_speaker_ids"[^>]*checked', page)
    assert re.search(r'name="instr_verbatim_level" value="verbatim"[^>]*checked', page)
    assert not re.search(r'name="rush"[^>]*checked', page)
    assert not re.search(r'name="addon_video_deliverables"[^>]*checked', page)


def test_the_order_history_no_longer_decides_anything(env, wav_bytes):
    for _ in range(3):
        env.order_from(env.place(wav_bytes))
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET source_lang = 'en', target_lang = 'sw' WHERE client_id = 'u1'")
    conn.commit()
    conn.close()
    page = env.client.get("/account").text
    assert "Your choices from last time" not in page and "usually order" not in page   # would outlive the cookies
    assert not hasattr(env.db, "usual_languages")


def test_the_form_writes_the_cookie_only_where_and_how_it_should():
    js = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert "Path=/account; SameSite=Lax" in js and "31536000" in js        # a year, the account pages only
    assert 'protocol === "https:"' in js
    assert 'getItem("kauli_cookie_consent") === "declined"' in js          # "Necessary only": nothing is written
    assert "if (!form.dataset.prefsOwner || cookiesDeclined()) return;" in js
    assert "slice(-2)" in js                                               # the last two deliveries
    assert "writePrefs(form, null, 0)" in js                               # "reset to the defaults" deletes it
    assert js.index("rememberChoices(form);") > js.index("if (!step1Valid()) return;")   # only for a sent order


def test_the_cookie_is_disclosed_where_cookies_are_explained(env):
    privacy = (TEMPLATES / "privacy.html").read_text(encoding="utf-8")
    assert "kauli_prefs" in privacy and "Clearing your browser's cookies" in privacy
    assert "exactly one cookie" not in privacy
    base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    assert "preferences cookie" in base and "clearing your cookies resets it" in base
    assert order_memory.COOKIE == "kauli_prefs" and "kauli_prefs" in env.client.get("/account").text
