"""Long file names (often a link's random id) show only their first part in lists and banners, so screens stay short;
the full name stays in the hover title. Also the menu's plan card and its upgrade button."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import engagement  # noqa: E402
from webapp.display import clean_file_name, short_name, tidy_order_file_names  # noqa: E402

LONG = "1f3a8a4eb90b5c7e53dcbcc1bfaf6ab54bB8HDwq-mp4.m4a"


def test_the_format_is_never_shown_twice():
    assert clean_file_name("3080fB2EUS4r-mp4.mp4") == "3080fB2EUS4r.mp4"
    assert clean_file_name("call-mp4.m4a") == "call.m4a" and clean_file_name("talk_mp3.mp3") == "talk.mp3"
    assert clean_file_name("clip.mp4.mp4") == "clip.mp4"
    for kept in ("Board meeting.mp4", "mp4.mp4", "-mp4.mp4", "notes", ""):
        assert clean_file_name(kept) == kept, kept                              # nothing else is touched


def test_orders_keep_the_clean_name_new_and_old(env):
    env.db.create_order("cn1", "u1", "WZU7YB9N-mp4.mp4", "/tmp/none.wav", "sw", "en", "free",
                        "stub", "stub", "stub", "/tmp/x")
    assert tidy_order_file_names(env.db.get_conn()) == 1                        # saved before: tidied at start-up
    assert env.db.get_order("cn1")["original_filename"] == "WZU7YB9N.mp4"
    assert tidy_order_file_names(env.db.get_conn()) == 0                        # once is enough
    src = (Path(__file__).parent.parent / "webapp" / "app.py").read_text(encoding="utf-8")
    assert "original_filename=display.clean_file_name(original_filename)" in src      # a new order is saved clean


def test_a_long_name_keeps_its_first_part_and_its_extension():
    assert short_name(LONG) == "1f3a8a4eb90b5c7e53dcbcc….m4a" and len(short_name(LONG)) == 28
    assert "mp4" not in short_name("3080fB2EUS4r-mp4.mp4").replace(".mp4", "")
    assert short_name("Board meeting.mp4") == "Board meeting.mp4"                  # short names are untouched
    assert short_name("x" * 60) == "x" * 27 + "…"                              # no extension, plain cut
    assert short_name(None) == "" and len(short_name(LONG, 40)) <= 40


def test_lists_and_the_pay_banner_show_the_short_name(env):
    env.db.create_order("ln1", "u1", LONG, "/tmp/none.wav", "sw", "en", "free", "stub", "stub", "stub", "/tmp/none-out")
    env.db.set_order_billing("ln1", "transcribe", 10.0, 4.5, review_tier="ai")
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'pending_payment', created_at = ? WHERE id = 'ln1'", (time.time(),))
    conn.execute("INSERT INTO notes (id, client_id, author_id, title, body_html, created_at, updated_at) "
                 "VALUES ('n1', 'u1', 'u1', ?, '<p>Hi</p>', ?, ?)", (LONG, time.time(), time.time()))
    conn.commit()
    conn.close()
    assert engagement.next_step("u1")["text"] == f"{short_name(LONG)} · $4.50"
    notes = env.client.get("/account/notes").text
    assert f'title="{LONG}">{short_name(LONG, 40)}</strong>' in notes
    home = env.client.get("/account/home").text
    assert f'title="{LONG}">{short_name(LONG)}</strong>' in home


def _plan(env, plan, used=0.0):
    from webapp import billing
    if plan != "free":
        env.db.set_subscription_plan("u1", plan, 30)
    conn = env.db.get_conn()
    conn.execute("UPDATE subscriptions SET minutes_used_this_period = ? WHERE user_id = 'u1'", (used,))
    conn.commit()
    conn.close()
    return billing.plan_included_minutes(plan)


def test_the_menu_shows_the_plan_and_asks_free_accounts_to_upgrade(env):
    home = env.client.get("/account/home").text
    assert 'class="sb-plan' in home and "min left" in home
    assert 'class="sb-upgrade"' in home and "Upgrade to Pro" in home
    assert 'href="/account/billing/start?plan=pro"' in home
    assert "Transcribe / translate" in home              # the Upload & Process card says what it does


def test_pro_is_asked_only_when_minutes_run_low_and_premium_never(env):
    total = _plan(env, "pro")
    home = env.client.get("/account/home").text
    assert 'class="sb-plan' in home and ">Pro<" in home and 'class="sb-upgrade"' not in home
    _plan(env, "pro", used=total * 0.8)
    home = env.client.get("/account/home").text
    assert "Upgrade to Premium" in home and "sb-plan is-low" in home
    _plan(env, "premium", used=10_000)
    assert 'class="sb-upgrade"' not in env.client.get("/account/home").text
