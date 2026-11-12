"""Old orders that were parked for a staff sign-off nobody asked for.

Before the price and the delivery choice existed, every order was marked 'human' by the column default and parked
for review once the AI draft was done. Those orders carry no price breakdown: nobody chose a person to check them,
and the draft finished long ago, so they sat in "In staff review" for months.

  release_unpriced_awaiting_review()   turn them into Instant AI orders, ready for the customer, and return their ids

No email goes out (the orders are months old). An order a person did ask for stays where it is: one with a price
breakdown, a human voice-over request, or a content-safety flag. It runs on every start and finds nothing the
second time.
"""
from __future__ import annotations

import time

from . import db


def release_unpriced_awaiting_review() -> list[str]:
    conn = db.get_conn()
    try:
        ids = [row["id"] for row in conn.execute(
            """SELECT id FROM orders WHERE status = 'awaiting_review' AND review_tier = 'human'
               AND cost_breakdown_json IS NULL AND content_safety_flagged = 0 AND wants_human_voice_over = 0""")]
        now = time.time()
        for order_id in ids:
            conn.execute("UPDATE orders SET review_tier = 'ai', status = 'ready_for_delivery', updated_at = ?, "
                         "status_changed_at = ? WHERE id = ?", (now, now, order_id))
        conn.commit()
        return ids
    finally:
        conn.close()
