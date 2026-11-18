"""Keeping the free try for the people it is meant for: limits that cannot be reset by cancelling, clearing cookies or
waiting for a restart.

Every free try that gets as far as an order is written to the security log the moment the order exists, whether the
visitor then cancels or not (an order that is started and cancelled has still cost the work already done). Limits read
that log, so they survive a restart, and removing a cancelled guest account does not remove the count:
  - per address: 3 a day;
  - per network (the /24 of an IPv4 address, the /64 of an IPv6 one): 8 a day, so a block of addresses does not get
    8 x 3;
  - per device (a signed cookie given at the first check): 3 a day;
  - in total: the site's daily number (app.GUEST_TRIALS_PER_DAY);
  - at once: no more than MAX_BUSY free tries being processed at the same moment, to keep the cost bounded.
A request that is plainly a script (no browser name, or one of the usual script and crawler names) is refused. None of
these limits touches a signed-in customer, and a try that is refused before an order exists uses none of them.
Not included: a CAPTCHA. If scripted use appears anyway, Cloudflare Turnstile is the next step (it needs a key from the
site's Cloudflare dashboard).
"""
from __future__ import annotations

import re
import secrets
import time

from itsdangerous import BadSignature, URLSafeSerializer

from . import db, rate_limit

KIND = "guest_try"
PER_IP, PER_SUBNET, PER_DEVICE, WINDOW_S = 3, 8, 3, 86400
MAX_BUSY = 6
COOKIE = "kauli_try"
COOKIE_AGE_S = 365 * 86400
SCRIPTS = re.compile(r"curl|wget|python|httpx|requests|aiohttp|scrapy|java/|go-http|okhttp/|libwww|bot|spider|crawl|"
                     r"headless|phantom", re.I)
A = None


def register(app_module) -> None:
    global A
    A = app_module


# ---------------------------------------------------------------------------------------------------- who is asking
def _signer() -> URLSafeSerializer:
    return URLSafeSerializer(A._session_secret, salt="guest-device")


def device_of(request) -> str | None:
    """The device this browser was given at its first check, or None (no cookie, or one that was tampered with)."""
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    try:
        value = _signer().loads(raw)
    except BadSignature:
        return None
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{16}", value) else None


def new_device() -> tuple[str, str]:
    """(device id, the signed cookie value to store)."""
    device = secrets.token_hex(8)
    return device, _signer().dumps(device)


def subnet_of(ip: str) -> str:
    """The network an address belongs to: the first three parts of an IPv4 address, the first four of an IPv6 one."""
    parts = ip.split(":") if ":" in ip else ip.split(".")
    return ":".join(parts[:4]) if ":" in ip else ".".join(parts[:3])


def looks_automated(request) -> bool:
    agent = request.headers.get("user-agent", "")
    return len(agent) < 10 or bool(SCRIPTS.search(agent))


# --------------------------------------------------------------------------------------------------- the counting
def _count(clause: str, params: tuple) -> int:
    conn = db.get_conn()
    try:
        row = conn.execute(f"SELECT COUNT(*) AS n FROM security_events WHERE kind = ? AND created_at > ? AND {clause}",
                           (KIND, time.time() - WINDOW_S, *params)).fetchone()
        return row["n"]
    finally:
        conn.close()


def usage(request, device: str | None) -> dict:
    ip = rate_limit.client_ip(request)
    return {"ip": _count("ip_address = ?", (ip,)),
            "subnet": _count("detail LIKE ?", (f"%;n={subnet_of(ip)}",)),
            "device": _count("detail LIKE ?", (f"d={device};%",)) if device else 0,
            "total": _count("1 = 1", ())}


def closed_message(request, device: str | None, daily_total: int) -> str | None:
    """Why this visitor cannot start another free try now, or None."""
    used = usage(request, device)
    if used["ip"] >= PER_IP or used["subnet"] >= PER_SUBNET or used["device"] >= PER_DEVICE:
        return "You have used today's free tries. Create a free account to carry on."
    if used["total"] >= daily_total:
        return "Today's free tries are all used. Create a free account to carry on."
    return None


def busy() -> bool:
    """True while MAX_BUSY free tries are being worked on: a new one waits a few minutes."""
    conn = db.get_conn()
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM orders o JOIN users u ON u.id = o.client_id "
                           "WHERE u.is_guest = 1 AND o.status IN ('queued', 'processing')").fetchone()
        return row["n"] >= MAX_BUSY
    finally:
        conn.close()


def record(request, device: str | None) -> None:
    """Count a free try: written the moment its order exists, so cancelling it later does not give it back."""
    ip = rate_limit.client_ip(request)
    db.log_security_event(KIND, ip_address=ip, user_agent=request.headers.get("user-agent", "")[:200],
                          detail=f"d={device or '-'};n={subnet_of(ip)}")
