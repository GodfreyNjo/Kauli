"""An order waiting for its human review shows a calm status screen: the ring, the four steps, the date, two buttons."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401


def _waiting(env, wav, status="awaiting_review"):
    order = env.order_from(env.place(wav, review_tier="human"))
    env.db.update_order_status(order["id"], status)
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET deadline_at = ? WHERE id = ?", (time.time() + 86400, order["id"]))
    conn.commit()
    return order, env.client.get(f"/account/orders/{order['id']}").text


def test_an_order_in_review_shows_the_status_screen(env, wav_bytes):
    order, page = _waiting(env, wav_bytes)
    hero = page.split('class="card od-wait"')[1].split("</section>")[0]
    assert 'id="odw-title"' in hero and "We'll notify you when it's ready." in hero and "odw-ring-fg" in hero
    labels = [part.split("</span>")[0] for part in hero.split('class="odw-label">')[1:]]
    assert labels == ["Submitted", "Processing", "In review", "Delivered"]
    assert hero.count("odw-done") >= 2 and "odw-current" in hero and "Ready by " in hero
    assert 'id="odw-ask"' in hero and 'id="odw-revise"' in hero
    assert "Ask about this order" in hero and "Request a revision" in hero
    assert 'id="ask-assistant"' in page                       # the buttons hand over to the assistant already there


def test_an_order_the_team_is_looking_into_says_so_and_a_finished_one_has_no_such_screen(env, wav_bytes):
    order, page = _waiting(env, wav_bytes, "editor_returned")
    assert "Our team is looking into something on this order." in page and "odw-current" in page
    env.db.update_order_status(order["id"], "ready_for_delivery")
    assert "od-wait" not in env.client.get(f"/account/orders/{order['id']}").text


def test_the_status_screen_has_its_styles_and_respects_reduced_motion():
    css = (Path(__file__).parent.parent / "webapp" / "static" / "style.css").read_text(encoding="utf-8")
    assert ".odw-steps" in css and ".odw-ring-fg" in css and "@keyframes odw-spin" in css
    assert "prefers-reduced-motion: reduce) { .odw-ring-fg { animation: none; }" in css


def test_the_macro_text_box_in_ereri_has_room_to_show_the_whole_word():
    css = (Path(__file__).parent.parent / "webapp" / "static" / "style.css").read_text(encoding="utf-8")
    assert '.macro-row input[type="text"] { flex: 1 1 240px; min-width: 200px;' in css
    assert ".macro-row { flex-wrap: wrap;" in css
