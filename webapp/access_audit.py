"""Who looked at a customer's recording, and who confirmed consent to clone a voice: both go to security_events.

Staff open customers' orders to review them, so every opening is recorded: the order page, the editor (Ereri), the
source audio, and any download or export of an order made by a staff account. One row per person, order and kind of
access every 10 minutes (an audio player asks for the file many times while it plays). Admins read them on
/staff/security, filtered by "staff_viewed_order".

consent() replaces db.set_voice_clone_consent at its two call sites: the order keeps its consent columns, and the
confirmation is also written to the append-only event log (who, when, from where, and what they agreed to), so it
cannot be quietly changed later.
"""
from __future__ import annotations

import re
import time

from . import db, rate_limit

A = None
_STAFF_PATH = re.compile(r"^/staff/orders/([0-9a-f]{10})(/editor|/source-audio)?/?$")
_ORDER_FILE = re.compile(r"^/(?:account|client)/orders/([0-9a-f]{10})/(download|export|captioned-video)")
_seen: dict[tuple, float] = {}
WINDOW_SECONDS = 600
CONSENT_TEXT = ("The speaker in this recording agreed to their voice being cloned for this order, and the person "
                "ordering is allowed to give that consent.")


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.middleware("http")(_log_staff_access)
    from . import token_vault
    token_vault.migrate_youtube()                 # seal any YouTube token still stored in plain text


def what(path: str) -> tuple[str, str] | None:
    """(order id, kind of access) when this path opens a customer's order or files, else None."""
    m = _STAFF_PATH.match(path)
    if m:
        return m.group(1), {"/editor": "editor", "/source-audio": "source audio"}.get(m.group(2) or "", "order page")
    m = _ORDER_FILE.match(path)
    return (m.group(1), m.group(2)) if m else None


def _first_in_window(key: tuple) -> bool:
    now = time.time()
    if len(_seen) > 5000:
        for k in [k for k, at in _seen.items() if now - at > WINDOW_SECONDS]:
            _seen.pop(k, None)
    if now - _seen.get(key, 0) < WINDOW_SECONDS:
        return False
    _seen[key] = now
    return True


async def _log_staff_access(request, call_next):
    response = await call_next(request)
    hit = what(request.url.path) if request.method == "GET" and response.status_code < 400 else None
    if hit:
        try:
            user = A.current_user(request)
        except Exception:  # noqa: BLE001 - the page has been served; a lookup problem must not break it
            user = None
        if user and user["role"] == "staff" and _first_in_window((user["id"], *hit)):
            db.log_security_event("staff_viewed_order", user_id=None, actor_user_id=user["id"], email=user["email"],
                                  ip_address=rate_limit.client_ip(request), detail=f"order {hit[0]}: {hit[1]}")
    return response


def consent(order_id: str, request) -> None:
    """Record a voice-cloning consent on the order and in the event log."""
    ip = request.client.host if request.client else None
    db.set_voice_clone_consent(order_id, ip)
    try:
        user = A.current_user(request)
    except Exception:  # noqa: BLE001
        user = None
    db.log_security_event("voice_clone_consent", user_id=user["id"] if user else None,
                          email=user["email"] if user else None, ip_address=ip,
                          user_agent=(request.headers.get("user-agent") or "")[:300],
                          detail=f"order {order_id}: {CONSENT_TEXT}")
