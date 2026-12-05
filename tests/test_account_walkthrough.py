"""Fixes from walking through the customer account as a customer (December 2026)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401

STATIC = Path(__file__).parent.parent / "webapp" / "static"
BROWSER = {"accept": "text/html,application/xhtml+xml"}


def test_a_bare_not_found_message_becomes_a_page_with_a_way_back(env):
    page = env.client.get("/account/orders/nope123456", headers=BROWSER)
    assert page.status_code == 404 and '<main class="fe-page"' in page.text
    assert "Order not found." in page.text and 'href="/account"' in page.text and "Go to your orders" in page.text
    assert page.headers["x-robots-tag"] == "noindex"
    program = env.client.get("/account/orders/nope123456")                     # programs keep the plain answer
    assert program.status_code == 404 and "fe-page" not in program.text


def test_an_order_we_cannot_take_is_refused_before_the_file_is_uploaded(env):
    form = {"service_level": "dub", "review_tier": "ai", "source_lang": "en", "target_lang": "sw", "minutes": "2"}
    answer = env.client.post("/account/orders/quote", data=form).json()      # no translator connected in tests
    assert answer.get("blocked") and "translation" in answer["blocked"].lower()
    same = env.client.post("/account/orders/quote", data={**form, "service_level": "transcribe"}).json()
    assert "blocked" not in same
    script = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert "payUrl && payUrl.blocked" in script and 'setAttribute("data-phase", "error")' in script


def test_the_order_page_is_named_after_the_file_and_says_what_it_holds(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "<title>clip.wav" in page and f"<title>Order {order['id']}" not in page
    assert "Transcript &amp; translation" not in page


def test_files_the_visitor_picks_can_be_measured_and_played_before_upload(env):
    policy = env.client.get("/").headers["content-security-policy"]
    assert "media-src 'self' blob:" in policy and "default-src 'self'" in policy


def test_the_order_window_keeps_its_choices_in_view(env):
    script = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert "extrasBox.open = true" not in script                  # the extras no longer open over the main choices
    assert "hrOptions.hidden = isAiTier" in script and 'titles[selected.value]' in script
    assert "function bindFoldAway" in script


def test_minutes_left_are_written_with_thousands_separators(env):
    template = (Path(__file__).parent.parent / "webapp" / "templates" / "billing.html").read_text(encoding="utf-8")
    assert '"%.1f"|format(free_minutes_remaining)' not in template and "'{:,.1f}'" in template


def test_the_attention_badge_counts_only_what_waits_on_the_customer(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))                       # Instant AI: being made, nothing to do
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'processing' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    assert 'class="nav-badge"' not in env.client.get("/account/home").text
    env.order_from(env.place(wav_bytes, review_tier="human"))           # waits for payment: that is on the customer
    assert 'class="nav-badge"' in env.client.get("/account/home").text


def test_a_customer_can_play_their_own_upload_before_choosing_a_plan(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    conn = env.db.get_conn()
    conn.execute("UPDATE users SET plan_chosen_at = NULL WHERE id = 'u1'")
    conn.commit()
    conn.close()
    played = env.client.get(f"/account/orders/{order['id']}/download/source")
    assert played.status_code == 200 and played.headers["content-type"].startswith("audio/")
    assert "inline" in played.headers.get("content-disposition", "inline")
    kept = env.client.get(f"/account/orders/{order['id']}/download/transcript")    # results still wait for a plan
    assert kept.status_code in (303, 404)


def test_the_order_details_name_the_languages_and_the_service(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "accurate AI transcription and translation" not in page
    assert "en → en" not in page


def test_a_saved_form_leaves_nothing_behind_and_scripts_refresh_after_a_change(env):
    script = (STATIC / "persist.js").read_text(encoding="utf-8")
    assert "if (entry.sent) return;" in script and "en.sent = true;" in script
    assert "if (en.sent) del(" in script                                # the unload save does not write it back
    home = env.client.get("/account/home").text
    assert "/static/persist.js?v=2" not in home and "/static/persist.js?v=" in home


def test_the_upload_window_is_short_with_one_link_box_and_no_price_by_the_button(env):
    page = env.client.get("/account").text
    assert 'class="dz-hint">Audio or video, up to 2 GB each<' in page
    assert 'placeholder="Paste a video or Drive link"' in page and 'title="Google Drive"' in page
    assert "Supported platforms:" not in page                                  # the icons say it
    assert 'id="ow-total"' not in page and 'id="link-status"' in page     # no price beside Submit
    cloud = (STATIC / "cloud_import.js").read_text(encoding="utf-8")
    assert "window.kauliIsCloudLink" in cloud and "window.kauliImportLink" in cloud
    wizard = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert "importCloudLink(" in wizard and "function bindFooterTotal" not in wizard
    assert 'kT("Add another file")' in wizard
    persist = (STATIC / "persist.js").read_text(encoding="utf-8")
    assert "return touched.length > 0;" in persist                       # a remembered step alone shows no note
