"""Removing a free try completely, with no message to the visitor: the files, the order and the temporary guest account.

Used when someone cancels while their file is uploading, being checked or being processed, or cancels from the
result page. Only guest accounts (users.is_guest = 1) can be removed this way; a real account's orders are never
touched here (a signed-in customer deletes an order through order_delete.py, with its own safeguards).

What goes: the uploaded recording and the output folder (only paths inside the upload and output folders), every row
about the guest's orders in any table, the guest's own rows, and the guest account. What stays: the security event log
(it records that something happened, not the content). A background job that is still running when its order is removed
cannot be stopped from here; it finds nothing to update, and the folders are swept again a little later so nothing it
wrote in the meantime is left behind.
"""
from __future__ import annotations

import contextlib
import shutil
import sqlite3
import sys
import threading
import time
from pathlib import Path

from . import db

KEEP_TABLES = {"security_events"}
SWEEP_AFTER_S = (60, 300, 1800)            # the folders are removed again at these delays (a job may still write)
KEEP_UNCLAIMED_S = 6 * 3600                # an unclaimed try is removed this long after it was made
KEEP_EMAILED_S = 7 * 86400                 # unless a sign-in link was emailed for it: then this long
SWEEP_EVERY_S = 3600
A = None


def register(app_module) -> None:
    global A
    A = app_module
    if "pytest" not in sys.modules:
        threading.Thread(target=_sweep_forever, daemon=True).start()


def _is_guest(conn, user_id: str) -> bool:
    row = conn.execute("SELECT is_guest FROM users WHERE id = ?", (user_id,)).fetchone()
    return bool(row and row["is_guest"])


def _roots() -> list[Path]:
    return [Path(A.UPLOAD_DIR).resolve(), Path(A.OUTPUT_DIR).resolve()]


def remove_paths(paths: list[str]) -> None:
    """Delete these files or folders, but only when they are inside the upload and output folders."""
    roots = _roots()
    for raw in paths:
        if not raw:
            continue
        path = Path(raw)
        try:
            real = path.resolve()
        except OSError:
            continue
        if not any(real != root and real.is_relative_to(root) for root in roots):
            continue
        if real.is_dir():
            shutil.rmtree(real, ignore_errors=True)
        else:
            real.unlink(missing_ok=True)


def _columns(conn, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}


def _tables(conn) -> list[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall()
    return [r["name"] for r in rows if r["name"] not in KEEP_TABLES | {"users", "orders"}]


def _delete_where(conn, table: str, column: str, values: list[str]) -> None:
    if not values or column not in _columns(conn, table):
        return
    marks = ", ".join("?" * len(values))
    with contextlib.suppress(sqlite3.Error):             # a table with its own rules about deletion: leave it
        conn.execute(f'DELETE FROM "{table}" WHERE "{column}" IN ({marks})', values)


def _purge_rows(conn, guest_id: str, order_ids: list[str]) -> None:
    for table in _tables(conn):
        _delete_where(conn, table, "order_id", order_ids)
    for table in _tables(conn):
        for column in ("user_id", "client_id", "recipient_id", "owner_id", "guest_id"):
            _delete_where(conn, table, column, [guest_id])
    _delete_where(conn, "orders", "id", order_ids)
    conn.execute("DELETE FROM users WHERE id = ? AND is_guest = 1", (guest_id,))


def discard(guest_id: str) -> int:
    """Remove this guest's orders, files and account. Returns how many orders were removed (0 for a non-guest)."""
    conn = db.get_conn()
    try:
        if not _is_guest(conn, guest_id):
            return 0
        orders = conn.execute("SELECT id, audio_path, outdir FROM orders WHERE client_id = ?", (guest_id,)).fetchall()
        paths = [p for o in orders for p in (o["audio_path"], o["outdir"])]
        _purge_rows(conn, guest_id, [o["id"] for o in orders])
        conn.commit()
    finally:
        conn.close()
    remove_paths(paths)
    for delay in SWEEP_AFTER_S:
        timer = threading.Timer(delay, remove_paths, args=(paths,))
        timer.daemon = True
        timer.start()
    return len(orders)


def expired_guests(now: float | None = None) -> list[str]:
    """Guest accounts made more than KEEP_UNCLAIMED_S ago whose try was never opened in a real account. One whose
    owner asked for a sign-in link by email is kept for a week, to give the link time to be opened."""
    now = now or time.time()
    conn = db.get_conn()
    try:
        rows = conn.execute("SELECT id FROM users WHERE is_guest = 1 AND COALESCE(account_status, '') != 'closed' "
                            "AND created_at < ? AND id NOT IN (SELECT guest_id FROM guest_claims WHERE created_at > ?)",
                            (now - KEEP_UNCLAIMED_S, now - KEEP_EMAILED_S)).fetchall()
        return [r["id"] for r in rows]
    finally:
        conn.close()


def sweep() -> int:
    """Remove every expired unclaimed try. Returns how many guests were removed."""
    removed = 0
    for guest_id in expired_guests():
        discard(guest_id)
        removed += 1
    return removed


def _sweep_forever() -> None:
    time.sleep(120)
    while True:
        with contextlib.suppress(Exception):             # a clean-up that fails now is tried again in an hour
            sweep()
        time.sleep(SWEEP_EVERY_S)
