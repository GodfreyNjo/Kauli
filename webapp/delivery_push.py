"""Pushing a delivery to the client, so nobody has to come and fetch it.

When a project is delivered, the webhook the client set up in their account is called with the links to the files,
signed the same way as the other Kauli webhooks. From there their own automation (or Zapier or Make) can put the files
in Drive, Dropbox, storage or a review tool.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time

import httpx

from . import db, logging_setup

log = logging_setup.get_logger("delivery")
EVENT = "project.delivered"


def payload(base: str, project: dict, quote: dict, order) -> dict:
    page = f"{base}/p/{project['token']}"
    return {"event": EVENT, "project": {"quotation": quote["number"], "title": quote["title"], "page": page},
            "order": {"id": order["id"], "file": order["original_filename"], "language": order["target_lang"]},
            "files": {"delivery_pack": f"{page}/files/{order['id']}.zip",
                      "studio_pack": f"{page}/studio/{order['id']}.zip"}}


def push(app, base: str, project: dict, quote: dict, order) -> bool:
    """Call the client's webhook for one delivered job. True when their system accepted it; never raises."""
    hook = db.get_client_webhook(order["client_id"])
    if not hook or not app._is_safe_webhook_url(hook["url"]):     # checked again at the moment of sending
        return False
    body = json.dumps(payload(base, project, quote, order), separators=(",", ":")).encode()
    stamp = str(int(time.time()))
    signature = hmac.new(hook["secret"].encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    status = None
    try:
        reply = httpx.post(hook["url"], content=body, timeout=10.0, follow_redirects=False, headers={
            "Content-Type": "application/json", "X-Kauli-Timestamp": stamp,
            "X-Kauli-Signature": f"sha256={signature}"})
        status = reply.status_code
        accepted = 200 <= status < 300
        error = "" if accepted else f"HTTP {status}"
    except httpx.HTTPError as exc:
        accepted, error = False, str(exc)[:200]
    try:
        db.log_webhook_delivery(order["client_id"], order["id"], EVENT, accepted, status, error)
    except Exception:  # noqa: BLE001 - a log line must not undo a delivery
        log.warning("could not log a delivery push", exc_info=True)
    return accepted
