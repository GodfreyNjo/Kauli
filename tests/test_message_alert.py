"""A reply or update that arrives makes a short sound and a pop-up; the tab title shows the count."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import js_strings  # noqa: E402

JS = (Path(__file__).parent.parent / "webapp" / "static" / "assistant.js").read_text(encoding="utf-8")


def test_the_account_pages_carry_the_sound_switch(env):
    page = env.client.get("/account/home").text
    assert 'id="as-sound"' in page and 'id="as-toast"' in page


def test_a_new_important_message_chimes_and_shows_the_pop_up_together():
    assert JS.index("chime();") < JS.index("toast(fresh[0])")
    assert "function chime()" in JS and "createOscillator" in JS         # made in the browser: no sound file


def test_the_sound_waits_for_a_first_touch_and_obeys_the_off_switch():
    assert '"pointerdown", "keydown"' in JS            # browsers refuse sound before a click or key press
    assert 'audioCtx.state !== "running"' in JS
    assert "if (!soundOn()" in JS and 'localStorage.setItem(soundKey' in JS


def test_a_fresh_visit_backlog_stays_quiet_but_a_message_between_pages_does_not():
    assert "seenRaw !== null || !firstLook" in JS


def test_the_tab_title_carries_the_unread_count_while_the_tab_is_in_the_background():
    assert 'document.hidden ? "(" + unreadNow + ") "' in JS and "visibilitychange" in JS


def test_the_words_of_the_switch_are_translated_with_the_rest():
    found = js_strings.english_strings()
    assert "Sound on" in found and "Sound off" in found
