"""Paying to open one transcript.

The customer pays exactly what the order costs (PREPAY_MIN_USD is one cent, only so a price never rounds to nothing).
If a payment ever comes in above the price, what is over stays in their wallet as credit for their next order; nothing
is kept: the surplus is exactly the payment minus the order price.

  charge_amount(price, minimum)     what the card is charged for an order of this price (0 when there is nothing to pay)
  open_order(db, billing, payment, unlock_price)   open the order after the payment, and credit any surplus
"""
from __future__ import annotations


def charge_amount(price: float, minimum: float) -> float:
    return round(max(price, minimum), 2) if price > 0 else 0.0


def open_order(db, billing, payment, unlock_price) -> None:
    db.set_order_free_preview(payment["order_id"], False)
    order = db.get_order(payment["order_id"])
    surplus = round(float(payment["amount_usd"] or 0.0) - (unlock_price(order) if order else 0.0), 2)
    if surplus > 0:
        db.add_wallet_credits(payment["user_id"], billing.usd_to_credits(surplus))
