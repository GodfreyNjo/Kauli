"""Old orders that were parked for a staff sign-off nobody asked for are handed over.
An order a person was asked to check keeps waiting."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import legacy_orders  # noqa: E402

release = legacy_orders.release_unpriced_awaiting_review


def _park(env, order_id, **columns):
    """Make an order look like an August one: finished, waiting for review, tier 'human', no price breakdown."""
    values = {"status": "awaiting_review", "review_tier": "human", "cost_breakdown_json": None, **columns}
    conn = env.db.get_conn()
    sets = ", ".join(f"{name} = ?" for name in values)
    conn.execute(f"UPDATE orders SET {sets} WHERE id = ?", (*values.values(), order_id))
    conn.commit()
    conn.close()


def test_a_legacy_order_with_no_price_is_released_as_an_instant_ai_order(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    _park(env, order["id"])
    assert release() == [order["id"]]
    released = env.db.get_order(order["id"])
    assert released["status"] == "ready_for_delivery" and released["review_tier"] == "ai"
    assert release() == []                                                 # nothing left to do the second time


def test_the_released_order_opens_for_its_owner(env, wav_bytes):
    order = env.order_from(env.place(wav_bytes))
    _park(env, order["id"])
    release()
    page = env.client.get(f"/account/orders/{order['id']}")
    assert page.status_code == 200 and "In staff review" not in page.text


def test_an_order_a_person_was_asked_to_check_keeps_waiting(env, wav_bytes):
    chosen = env.order_from(env.place(wav_bytes, review_tier="human"))     # priced as human review: a person was chosen
    voice = env.order_from(env.place(wav_bytes))
    flagged = env.order_from(env.place(wav_bytes))
    _park(env, chosen["id"], cost_breakdown_json='{"review_tier": "human"}')
    _park(env, voice["id"], wants_human_voice_over=1)
    _park(env, flagged["id"], content_safety_flagged=1)
    assert release() == []
    for order in (chosen, voice, flagged):
        now = env.db.get_order(order["id"])
        assert now["status"] == "awaiting_review" and now["review_tier"] == "human"


def test_an_order_that_is_not_waiting_is_left_alone(env, wav_bytes):
    done = env.order_from(env.place(wav_bytes))
    _park(env, done["id"], status="delivered")
    assert release() == []
    assert env.db.get_order(done["id"])["status"] == "delivered"
