"""One checkout per order: paying again is never refused, and the same order cannot be paid for twice.

This is how the leading payment platforms do it (an idempotent checkout): every press of Pay for the same order and
amount opens the SAME card checkout, under the same reference, and the card provider accepts only one payment per
reference. So a customer can open the checkout, come back to Kauli (to change an instruction, or because the page was
closed), and press Pay again as often as they like: they land on the same checkout, and can only be charged once.
Before a checkout is reused or replaced, the earlier attempts for that order are checked:
  - one of them actually went through (the return to our site was missed): it is confirmed now, and the customer
    goes straight to their order;
  - a card checkout for the same amount from the last 24 hours: the customer goes back to it;
  - a second press or a second tab while that checkout is still being opened: it waits a few seconds for it and
    goes to the same one, so two checkouts are never opened side by side;
  - an M-Pesa prompt went to their phone under 2 minutes ago: they are asked to answer it first;
  - anything else (older than a day, a different amount, a switch to another way of paying) is marked "replaced"
    and a fresh checkout starts.
Last resort, never expected in normal use: if a payment still arrives for something already paid for (a replaced
checkout from days ago kept open and paid), it is not kept: refund_if_duplicate returns it in full and tells the
customer and staff. It runs before any payment is put to use (app._activate_payment).
"""
from __future__ import annotations

import json
import threading
import time
from urllib.parse import quote

from fastapi.responses import RedirectResponse

from . import billing, db

A = None
REUSE_WINDOW_S = 24 * 3600       # a card checkout this recent is reopened, not replaced
OPENING_S = 20                   # a checkout started this recently may still be being opened
MPESA_PROMPT_S = 120             # how long an M-Pesa PIN prompt stays on the phone
REPLACED = "replaced"
REFUNDED = "refunded"
_LOCK = threading.Lock()
_OPENING: dict = {}              # order id -> when a press of Pay started opening a checkout for it


def register(app_module) -> None:
    global A
    A = app_module


def _meta(payment) -> dict:
    try:
        meta = json.loads(payment["meta"] or "{}")
    except (TypeError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def _kind(payment) -> str:
    return _meta(payment).get("kind") or "order"


def _set_status(payment_id: str, status: str) -> None:
    conn = db.get_conn()
    try:
        conn.execute("UPDATE payments SET status = ? WHERE id = ?", (status, payment_id))
        conn.commit()
    finally:
        conn.close()


def unfinished(order_id: str, kind: str) -> list:
    """This order's checkouts of this kind that never finished, newest first."""
    conn = db.get_conn()
    try:
        rows = conn.execute("SELECT * FROM payments WHERE order_id = ? AND status = 'pending' ORDER BY created_at DESC",
                            (order_id,)).fetchall()
    finally:
        conn.close()
    return [r for r in rows if _kind(r) == kind]


def _claim(order_id: str) -> bool:
    """True for the press that may open a checkout; False when another press started one a moment ago."""
    with _LOCK:
        if time.time() - _OPENING.get(order_id, 0) < OPENING_S:
            return False
        _OPENING[order_id] = time.time()
        return True


def _wait_for_link(order_id: str, kind: str, seconds: float = 10.0) -> None:
    """Give a checkout that is being opened right now a few seconds to get its link."""
    start = time.time()
    while time.time() < start + seconds:
        rows = unfinished(order_id, kind)
        if any(_meta(p).get("authorization_url") for p in rows) or (not rows and time.time() > start + 2):
            return                                    # its link is ready, or nothing is being opened after all
        time.sleep(0.4)


def _went_through(payment, base_url: str) -> bool:
    """Ask the card provider whether this checkout was paid; if it was, put the payment to use now."""
    if payment["provider"] != "paystack":
        return False
    result = billing.paystack_verify(payment["id"])
    if result.get("status") != "success":
        return False
    A._activate_payment(payment, result.get("reference", payment["id"]), base_url=base_url)
    return (db.get_payment(payment["id"]) or {"status": ""})["status"] == "completed"


def settle(order_id: str, kind: str, amount_usd: float, provider: str, base_url: str) -> tuple[str, str | None]:
    """What to do with earlier unfinished checkouts before a new one: ("paid", None), ("resume", url),
    ("wait", message) or ("new", None). Every attempt it does not reuse is marked replaced."""
    if not _claim(order_id):
        _wait_for_link(order_id, kind)
    now = time.time()
    for payment in unfinished(order_id, kind):
        if _went_through(payment, base_url):
            return "paid", None
        age = now - float(payment["created_at"] or 0)
        url = _meta(payment).get("authorization_url")
        same_amount = abs(float(payment["amount_usd"] or 0) - float(amount_usd or 0)) < 0.005
        if provider == "paystack" == payment["provider"] and url and same_amount and age < REUSE_WINDOW_S:
            return "resume", url
        if payment["provider"] == "mpesa" and provider == "mpesa" and age < MPESA_PROMPT_S:
            return "wait", "We sent an M-Pesa prompt to your phone a moment ago. Enter your PIN there to finish."
        _set_status(payment["id"], REPLACED)
    return "new", None


def response(outcome: str, detail: str | None, order_id: str, back_url: str) -> RedirectResponse:
    if outcome == "paid":
        return RedirectResponse(f"/account/orders/{order_id}?notice={quote('Payment confirmed.')}", status_code=303)
    if outcome == "resume":
        return RedirectResponse(detail, status_code=303)
    return RedirectResponse(f"{back_url}?notice={quote(detail or '')}", status_code=303)


# ------------------------------------------------------------------------------------------ the last resort
def _already_paid(payment) -> bool:
    """True when what this payment is for has already been paid for, so taking it as well would charge twice."""
    kind, order_id = _kind(payment), payment["order_id"]
    if not order_id:
        return False
    conn = db.get_conn()
    try:
        others = conn.execute("SELECT meta FROM payments WHERE order_id = ? AND id != ? AND status = 'completed'",
                              (order_id, payment["id"])).fetchall()
    finally:
        conn.close()
    if any(_kind(r) == kind for r in others):
        return True
    if kind != "order":
        return False
    order = db.get_order(order_id)
    if not order or order["status"] != "pending_payment":
        return True                                   # already started (paid another way) or deleted
    return float(payment["amount_usd"] or 0) + 0.005 < float(order["cost_usd"] or 0)   # the order changed since


def refund_if_duplicate(payment, provider_reference: str) -> bool:
    """Run before a confirmed payment is put to use. True when it was a second payment for the same thing: it is
    recorded, returned in full (by the card provider; by hand for M-Pesa and bank) and nothing else happens."""
    row = db.get_payment(payment["id"]) or payment
    if row["status"] == REFUNDED:
        return True
    if row["status"] == "completed" or not _already_paid(row):
        return False
    if not db.complete_payment(row["id"], provider_reference, billing.PLAN_PERIOD_DAYS):
        return True                                   # the same confirmation arrived twice: the first one handles it
    refund = billing.paystack_refund(provider_reference) if row["provider"] == "paystack" else {"ok": False}
    _set_status(row["id"], REFUNDED)
    _tell(row, bool(refund.get("ok")), refund.get("error"))
    return True


def _tell(payment, refunded: bool, error: str | None) -> None:
    amount = f"${float(payment['amount_usd'] or 0):.2f}"
    how = ("refunded automatically" if refunded
           else f"NOT refunded automatically ({error or payment['provider']}): do it by hand")
    db.notify_all_staff("payment_received", f"Second payment of {amount} for order {payment['order_id']}, {how}",
                        link="/staff/billing")
    db.append_client_staff_note(payment["user_id"], f"Duplicate payment {payment['id']} ({amount}) {how}.")
    user = db.get_user(payment["user_id"])
    if not user or not A.mailer.email_configured():
        return
    when = ("It is on its way back to you now; banks usually show it within 5 to 10 working days." if refunded
            else "We are sending it back to you by hand within one working day.")
    body = (f"<p>Hi {user['display_name']},</p><p>This order was already paid for, so we did not keep your second "
            f"payment of {amount}. {when}</p><p>You were only charged once for this order.</p>")
    html = A.mailer.wrap_email_html(body, title="Your second payment is being refunded", base_url="")
    A.mailer.send_as("billing", user["email"], "Your second payment is being refunded", html,
                     f"This order was already paid for, so we did not keep your second payment of {amount}. {when}")
