"""Orders that were being worked on when the server restarted are picked up again, so nothing waits on staff.

A deploy or a crash stops the background worker threads mid-job, and before this the order stayed "processing" for
ever: an Instant AI order, which should ship by itself, needed someone to notice and press Retry. Now, when the app
starts, every order still marked queued or processing is handed back to the worker:
  - resume=True when the order already has a manifest (the speech recognition ran: we do not pay for it twice);
  - resume=False when nothing was saved yet (it starts from the beginning).
It runs once, a little after the app has started, on its own thread (like the app's other background loops), and
not under the test runner, where orders are made up and the worker is a stand-in.
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from . import db

A = None
DELAY_SECONDS = 20
ACTIVE = ("queued", "processing")


def stalled_orders() -> list:
    conn = db.get_conn()
    try:
        return [dict(r) for r in conn.execute(
            f"SELECT id, outdir FROM orders WHERE status IN ({', '.join('?' * len(ACTIVE))}) ORDER BY created_at",
            ACTIVE).fetchall()]
    finally:
        conn.close()


def recover() -> int:
    """Hand every interrupted order back to the worker. Returns how many were restarted."""
    restarted = 0
    for order in stalled_orders():
        has_manifest = bool(order["outdir"]) and (Path(order["outdir"]) / "manifest.json").exists()
        try:
            A.worker.submit_job(order["id"], resume=has_manifest)
            restarted += 1
        except Exception as exc:  # noqa: BLE001 - one bad order must not stop the others
            A.api_log.warning("job recovery failed", extra={"order_id": order["id"], "error": str(exc)})
    if restarted:
        A.api_log.info("job recovery", extra={"restarted": restarted})
    return restarted


def _later() -> None:
    time.sleep(DELAY_SECONDS)
    recover()


def register(app_module) -> None:
    global A
    A = app_module
    from . import instant_ai_release
    instant_ai_release.start(app_module)            # Instant AI orders parked for review ship by themselves
    if "pytest" not in sys.modules:
        threading.Thread(target=_later, daemon=True).start()
