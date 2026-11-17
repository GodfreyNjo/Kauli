"""The payment reminder: someone placed an order, did not pay, and was never told it is still waiting.

On the live site, 14 orders worth $221.80 were waiting for payment and nothing ever reminded the customer; staff only
heard about it. This sends ONE plain email a few hours after the order, with a link that goes straight to payment, and
one more if they still have not paid two days later. It never offers a discount, never invents urgency, and says what
the order costs and that they can reply if something stopped them.

Who is emailed: real customers only (not staff, test, guest, closed or unsubscribed accounts), and only for an order
that is between AFTER_HOURS and UNTIL_DAYS old, so switching it on never writes to someone about an order from last
month. A customer at the payment page right now (a payment started in the last AFTER_HOURS) is left alone.
Staff switch it on or off at Staff > Lifecycle emails.
"""
from __future__ import annotations

import html
import os
import time
import uuid

from . import db, mailer

A = None
KIND = "pay_reminder"
AFTER_HOURS = 3.0
UNTIL_DAYS = 5.0
MAX_PER_CUSTOMER = 2
GAP_DAYS = 2.0
MAX_SENDS_PER_SWEEP = 25
HOUR, DAY = 3600, 86400
SUBJECT = "Your Kauli order is waiting"


def _base() -> str:
    return (os.environ.get("KAULI_PUBLIC_BASE_URL", "") or "https://kauli-forgemedia.com").rstrip("/")


def _ts(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def skip_reason(u) -> str:
    """Why this customer must not get the reminder, or '' when they can."""
    if u is None or u["role"] != "client":
        return "not a customer"
    keys = u.keys()
    if ("is_internal" in keys and u["is_internal"]) or ("is_guest" in keys and u["is_guest"]):
        return "internal, test or guest account"
    if "account_status" in keys and u["account_status"] == "closed":
        return "account closed"
    if u["marketing_consent_at"] and not u["marketing_consent"]:
        return "unsubscribed"
    return ""


def _history(conn, user_id: str) -> tuple[int, float]:
    row = conn.execute("SELECT COUNT(*) AS n, MAX(sent_at) AS last FROM engagement_messages "
                       "WHERE user_id = ? AND kind = ?", (user_id, KIND)).fetchone()
    return row["n"], _ts(row["last"])


def _at_checkout(conn, user_id: str, now: float) -> bool:
    """A payment they started in the last few hours: they are on the payment page, so do not email them."""
    rows = conn.execute("SELECT created_at FROM payments WHERE user_id = ? AND status = 'pending'",
                        (user_id,)).fetchall()
    return any(now - _ts(r["created_at"]) < AFTER_HOURS * HOUR for r in rows)


def _due(conn, user_id: str, now: float) -> bool:
    count, last = _history(conn, user_id)
    if count >= MAX_PER_CUSTOMER or (last and now - last < GAP_DAYS * DAY):
        return False
    return not _at_checkout(conn, user_id, now)


def candidates(now: float | None = None) -> list[dict]:
    """One entry per customer: their newest unpaid order inside the window, as {user, order}."""
    now = now or time.time()
    conn = db.get_conn()
    try:
        rows = conn.execute("SELECT id, client_id, original_filename, cost_usd, created_at FROM orders "
                            "WHERE status = 'pending_payment' AND COALESCE(cost_usd, 0) > 0 "
                            "ORDER BY created_at DESC").fetchall()
        picked: dict[str, dict] = {}
        for o in rows:
            age = now - _ts(o["created_at"])
            if o["client_id"] in picked or not AFTER_HOURS * HOUR <= age <= UNTIL_DAYS * DAY:
                continue
            user = db.get_user(o["client_id"])
            if not skip_reason(user) and _due(conn, o["client_id"], now):
                picked[o["client_id"]] = {"user": user, "order": dict(o)}
        return list(picked.values())
    finally:
        conn.close()


def _name(u) -> str:
    return (u["display_name"] or u["email"].split("@")[0]).strip()


def _short(filename: str) -> str:
    name = (filename or "your recording").strip()
    return name if len(name) <= 48 else name[:45] + "..."


def lines_for(order: dict) -> list[str]:
    return [f'Your recording "{_short(order["original_filename"])}" is uploaded and your order is set up. '
            "It starts as soon as the payment goes through.",
            f"Your total is ${float(order['cost_usd']):.2f}, and you choose how to pay on the next page.",
            "If something stopped you, such as the price, the way to pay, or not being sure about the result, "
            "just reply to this email and we will help."]


def compose(u, order: dict, base: str) -> tuple[str, str, str]:
    """(subject, plain text, html) for one reminder."""
    lines = lines_for(order)
    link = f"{base}/account/orders/{order['id']}/pay"
    unsub = f"{base}/unsubscribe/{u['id']}"
    team = A.TEAM_NAME if A else "Kauli Team"
    text = f"Hi {_name(u)},\n\n" + "\n\n".join(lines) + f"\n\n{link}\n\n{team}\n\nNo more of these emails: {unsub}"
    inner = (f'<p style="margin:0 0 14px;">Hi {html.escape(_name(u))},</p>'
             + "".join(f'<p style="margin:0 0 14px;">{html.escape(x)}</p>' for x in lines))
    page = mailer.wrap_email_html(inner, title="Your order is waiting", cta_text="Finish and start my order",
                                  signoff=team,
                                  cta_url=link,
                                  footer_note=f'<a href="{unsub}">Stop these emails</a>', base_url=base)
    return SUBJECT, text, page


def _record(conn, u, order: dict) -> None:
    conn.execute("INSERT INTO engagement_messages (id, user_id, kind, sent_at) VALUES (?, ?, ?, ?)",
                 (uuid.uuid4().hex, u["id"], KIND, time.time()))
    conn.commit()
    db.append_client_staff_note(u["id"], f"Payment reminder emailed for {_short(order['original_filename'])} "
                                         f"(${float(order['cost_usd']):.2f}, waiting for payment).")


def send(c: dict, base_url: str = "") -> bool:
    """Send one reminder and remember it. False when this person must not get it or email is not set up."""
    u, order = c["user"], c["order"]
    if skip_reason(u) or not mailer.email_configured():
        return False
    subject, text, page = compose(u, order, (base_url or _base()).rstrip("/"))
    ok, _detail = mailer.send_as("success", u["email"], subject, page, text, tags=["lifecycle-pay-reminder"])
    if not ok:
        return False
    conn = db.get_conn()
    try:
        _record(conn, u, order)
    finally:
        conn.close()
    return True


def sweep(base_url: str = "") -> int:
    """Run hourly. Does nothing while staff have it off (the switch lives in lifecycle.enabled)."""
    from . import lifecycle                      # imported here: lifecycle imports this module for its staff page
    if not lifecycle.enabled(KIND):
        return 0
    return sum(1 for c in candidates()[:MAX_SENDS_PER_SWEEP] if send(c, base_url))
