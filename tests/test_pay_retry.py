"""Paying again for an order is never refused, never charges twice, and the instructions can be changed first."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401


def _unpaid(env, wav_bytes, monkeypatch):
    monkeypatch.setattr(env.app, "probe_duration_minutes", lambda path: 191.7532)
    order = env.order_from(env.place(wav_bytes))
    assert order["status"] == "pending_payment"
    monkeypatch.setattr(env.app.billing, "paystack_configured", lambda: True)
    opened = []

    def initialize(email, amount, ref, *a, **k):
        opened.append(ref)
        return {"authorization_url": f"https://paystack.test/{ref}"}
    monkeypatch.setattr(env.app.billing, "paystack_initialize", initialize)
    return order, opened


def _payments(env, order_id):
    conn = env.db.get_conn()
    rows = conn.execute("SELECT * FROM payments WHERE order_id = ? ORDER BY created_at", (order_id,)).fetchall()
    conn.close()
    return rows


def test_pressing_pay_again_reopens_the_same_checkout_instead_of_refusing(env, wav_bytes, monkeypatch):
    order, opened = _unpaid(env, wav_bytes, monkeypatch)
    monkeypatch.setattr(env.app.billing, "paystack_verify", lambda ref: {"status": "abandoned"})
    first = env.client.post(f"/account/orders/{order['id']}/pay", data={"provider": "paystack"})
    page = env.client.get(f"/account/orders/{order['id']}/pay").text
    assert "you will only be charged once" in page and "try again in" not in page
    again = env.client.post(f"/account/orders/{order['id']}/pay", data={"provider": "paystack"})
    assert again.status_code == 303 and again.headers["location"] == first.headers["location"]   # same checkout
    assert len(opened) == 1 and len(_payments(env, order["id"])) == 1


def test_a_checkout_that_went_through_unseen_is_confirmed_instead_of_charged_again(env, wav_bytes, monkeypatch):
    order, opened = _unpaid(env, wav_bytes, monkeypatch)
    env.client.post(f"/account/orders/{order['id']}/pay", data={"provider": "paystack"})
    monkeypatch.setattr(env.app.billing, "paystack_verify", lambda ref: {"status": "success", "reference": "ps-1"})
    again = env.client.post(f"/account/orders/{order['id']}/pay", data={"provider": "paystack"})
    assert again.headers["location"].startswith(f"/account/orders/{order['id']}?notice=Payment")
    assert len(opened) == 1 and env.db.get_order(order["id"])["status"] == "queued"


def test_an_old_checkout_is_replaced_and_a_second_payment_is_refunded(env, wav_bytes, monkeypatch):
    order, opened = _unpaid(env, wav_bytes, monkeypatch)
    monkeypatch.setattr(env.app.billing, "paystack_verify", lambda ref: {"status": "abandoned"})
    env.client.post(f"/account/orders/{order['id']}/pay", data={"provider": "paystack"})
    conn = env.db.get_conn()
    conn.execute("UPDATE payments SET created_at = created_at - 25 * 3600 WHERE order_id = ?", (order["id"],))
    conn.commit()
    conn.close()
    env.client.post(f"/account/orders/{order['id']}/pay", data={"provider": "paystack"})
    old, new = _payments(env, order["id"])
    assert len(opened) == 2 and old["status"] == "replaced" and new["status"] == "pending"
    refunds = []
    monkeypatch.setattr(env.app.billing, "paystack_refund", lambda ref: refunds.append(ref) or {"ok": True})
    assert env.app._activate_payment(env.db.get_payment(new["id"]), "ps-new", base_url="http://test/")
    assert env.db.get_order(order["id"])["status"] == "queued"
    # the customer also finishes the old checkout, left open in another tab: it is refunded, not kept
    assert env.app._activate_payment(env.db.get_payment(old["id"]), "ps-old", base_url="http://test/") is False
    assert refunds == ["ps-old"] and env.db.get_payment(old["id"])["status"] == "refunded"
    assert env.app._activate_payment(env.db.get_payment(old["id"]), "ps-old", base_url="http://test/") is False
    assert refunds == ["ps-old"]                                   # a repeated confirmation refunds nothing more


def test_coming_back_from_the_card_page_unpaid_lands_on_the_payment_page_calmly(env, wav_bytes, monkeypatch):
    order, _ = _unpaid(env, wav_bytes, monkeypatch)
    env.client.post(f"/account/orders/{order['id']}/pay", data={"provider": "paystack"})
    pid = _payments(env, order["id"])[0]["id"]
    monkeypatch.setattr(env.app.billing, "paystack_verify", lambda ref: {"status": "abandoned"})
    back = env.client.get(f"/billing/callback/paystack?payment_id={pid}")
    assert back.headers["location"].startswith(f"/account/orders/{order['id']}/pay?notice=")


def test_the_instructions_can_be_changed_before_paying_and_the_price_stays(env, wav_bytes, monkeypatch):
    order, _ = _unpaid(env, wav_bytes, monkeypatch)
    pay = env.client.get(f"/account/orders/{order['id']}/pay").text
    assert f"/account/orders/{order['id']}/instructions" in pay
    assert "Anything else we should know?" in env.client.get(f"/account/orders/{order['id']}/instructions").text
    url = f"/account/orders/{order['id']}/instructions"
    saved = env.client.post(url, data={"instr_notes": "Names: Wanjiku, Kamau"})
    assert saved.headers["location"].startswith(f"/account/orders/{order['id']}/pay?notice=")
    after = env.db.get_order(order["id"])
    assert after["instr_notes"] == "Names: Wanjiku, Kamau" and after["cost_usd"] == order["cost_usd"]
    env.db.update_order_status(order["id"], "queued")
    late = env.client.post(f"/account/orders/{order['id']}/instructions", data={"instr_notes": "changed"})
    assert late.headers["location"] == f"/account/orders/{order['id']}"
    assert env.db.get_order(order["id"])["instr_notes"] != "changed"
