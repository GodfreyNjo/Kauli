"""Instant AI orders ship by themselves: none waits for a person to mark it ready.

The worker already delivers an Instant AI order the moment its draft is done. This is the safety net for the ones that
still end up in "In staff review": an order a person sent back and then resumed, one moved by hand, or anything
else that parks an Instant AI order. Every couple of minutes it finds Instant AI orders waiting for review whose
draft is finished (the manifest is on disk) and that have waited a few minutes, marks them ready and tells the
customer, exactly as the worker would have.

What it leaves alone, on purpose: an order a person was asked to check (Human-reviewed, a human voice-over), and
an order the content-safety check flagged, which always goes to a person before it can reach the customer.
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from . import db

A = None
GRACE_SECONDS = 180            # a person who has just resumed an order has a moment before the system finishes it
INTERVAL_SECONDS = 120


def waiting_orders() -> list:
    conn = db.get_conn()
    try:
        return [dict(r) for r in conn.execute(
            """SELECT id, outdir FROM orders WHERE status = 'awaiting_review' AND review_tier = 'ai'
               AND content_safety_flagged = 0 AND wants_human_voice_over = 0 AND status_changed_at < ?
               ORDER BY created_at""", (time.time() - GRACE_SECONDS,)).fetchall()]
    finally:
        conn.close()


def release() -> list[str]:
    """Mark every such order ready and tell its customer. Returns the ids released."""
    done = []
    for row in waiting_orders():
        if not row["outdir"] or not (Path(row["outdir"]) / "manifest.json").exists():
            continue                                        # no draft yet: nothing to ship
        db.update_order_status(row["id"], "ready_for_delivery")
        order = db.get_order(row["id"])
        try:
            A.worker.notify_client_order_ready(order)
            if A.worker.ai_order_ready_hook:
                A.worker.ai_order_ready_hook(order)
        except Exception as exc:  # noqa: BLE001 - an email or video-render problem must not undo a delivered order
            A.api_log.warning("instant ai release: notice failed", extra={"order_id": row["id"], "error": str(exc)})
        done.append(row["id"])
    if done:
        A.api_log.info("instant ai release", extra={"released": done})
    return done


def _loop() -> None:
    time.sleep(60)
    while True:
        try:
            release()
        except Exception as exc:  # noqa: BLE001 - the loop must survive anything
            A.api_log.warning("instant ai release failed", extra={"error": str(exc)})
        time.sleep(INTERVAL_SECONDS)


def start(app_module) -> None:
    global A
    A = app_module
    if "pytest" not in sys.modules:
        threading.Thread(target=_loop, daemon=True).start()
