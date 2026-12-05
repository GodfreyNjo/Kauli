"""A customer deletes an order: the recording and every file made from it go at once, like the leading services.

What happens, in this order:
  - only the order's owner can do it, after the usual "is it you?" check (sudo_mode), and never while the order is
    being worked on;
  - the uploaded recording and the order's output folder (transcript, translations, captions, dubbed audio) are
    deleted from the server; only paths inside the upload and output folders are ever touched;
  - the order row stays as a minimal record, so payments and receipts still add up, but its file name and notes are
    wiped and it is marked "deleted", which hides it from every list the customer sees;
  - the nightly backups drop the files within 30 days (backup_to_r2.sh keeps 30 days), which is what the Privacy
    Policy says.
A deleted first order still counts as a first order (db.list_orders_for_client(include_deleted=True)), so the free
first-order allowance cannot be had twice by deleting.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from urllib.parse import quote

from . import db, sudo_mode

router = APIRouter()
A = None
BUSY = ("queued", "processing", "awaiting_review", "editor_returned")
DELETED = "deleted"


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _inside(path: Path, roots: list[Path]) -> bool:
    try:
        real = path.resolve()
    except OSError:
        return False
    return any(real != root and real.is_relative_to(root) for root in roots)


def remove_files(order) -> int:
    """Delete the order's recording and output folder. Returns how many paths were removed."""
    roots = [Path(A.UPLOAD_DIR).resolve(), Path(A.OUTPUT_DIR).resolve()]
    removed = 0
    for raw in (order["audio_path"], order["outdir"]):
        if not raw:
            continue
        path = Path(raw)
        if not path.exists() or not _inside(path, roots):
            continue
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
        removed += 1
    return removed


def mark_deleted(order_id: str) -> None:
    conn = db.get_conn()
    try:
        conn.execute("UPDATE orders SET status = ?, original_filename = 'Deleted file', instr_notes = NULL, "
                     "status_changed_at = ? WHERE id = ?", (DELETED, time.time(), order_id))
        conn.commit()
    finally:
        conn.close()


@router.post("/account/orders/{order_id}/delete", dependencies=[Depends(sudo_mode.required)])
def delete_order(request: Request, order_id: str):
    user = A.current_user(request)
    if not user or user["role"] != "client":
        return RedirectResponse("/login", status_code=303)
    order = db.get_order(order_id)
    if not order or order["client_id"] != user["client_scope_id"] or order["status"] == DELETED:
        return RedirectResponse("/account/home", status_code=303)
    if order["status"] in BUSY:
        error = "This order is still being worked on. You can delete it once it is ready."
        return RedirectResponse(f"/account/orders/{order_id}?error={quote(error)}", status_code=303)
    remove_files(order)
    mark_deleted(order_id)
    db.log_security_event("order_deleted", user_id=user["id"], email=user["email"], detail=order_id)
    return RedirectResponse("/account/home?deleted=1", status_code=303)


@router.post("/account/orders/{order_id}/cancel")
def cancel_unpaid_order(request: Request, order_id: str):
    """An order that is still waiting for payment can be cancelled in one step: nothing was paid and nothing was done,
    so there is no "is it you?" check. Its recording goes, as with a delete."""
    user = A.current_user(request)
    if not user or user["role"] != "client":
        return RedirectResponse("/login", status_code=303)
    order = db.get_order(order_id)
    if not order or order["client_id"] != user["client_scope_id"] or order["status"] != "pending_payment":
        return RedirectResponse("/account/home", status_code=303)
    remove_files(order)
    mark_deleted(order_id)
    db.log_security_event("order_cancelled", user_id=user["id"], email=user["email"], detail=order_id)
    return RedirectResponse("/account/home?cancelled=1", status_code=303)
