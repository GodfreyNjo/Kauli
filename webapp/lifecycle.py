"""The messages that follow a sale, each sent from the person a customer would expect to hear from:

  - "We have your order" (Kauli Orders): only to a customer who is not on a plan and whose order has sat at the payment stage,
    unpaid, for more than ten minutes. It says the order is set up and links to payment. It is not sent when work starts,
    and not to anyone on a plan or anyone who is paying right now. On unless staff switch it off.
  - "How did it go?" (Kauli Customer Success): a few days after a delivery, asking for an honest review on Trustpilot. Everyone who got
    work delivered is asked on the same neutral terms (when their order was delivered), never picked by how happy they seem: Trustpilot's
    rules forbid inviting only the pleased customers, and the same email always carries a private way to tell us what went wrong.
  - "Time to come back?" (Kauli Customer Success): when a customer's own rhythm says they are due (the usual gap between their orders).
  - "You are one of our regulars" (Kauli Customer Success): recognition for customers with many orders. No money off: the standing rule is
    no discounts. The perks are attention (their replies are read first, they hear about new things first).
  - Win-back for customers who went quiet already exists in winback.py.

Everyone who unsubscribed from Kauli's emails is left out of the last three. Each message is recorded before it is sent, so a customer never
gets the same one twice even if sending fails. Everything except the order confirmation is OFF until staff switch it on at Staff > Lifecycle
emails, where they can see who would get it first and send a test to themselves.
"""
from __future__ import annotations

import html
import os
import re
import statistics
import time
import uuid

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from urllib.parse import quote, urlparse

from . import db, mailer, pay_reminder, site_analytics

router = APIRouter()
A = None
DAY = 86400
REVIEW_AFTER_DAYS = 2                  # ask this long after delivery...
REVIEW_WINDOW_DAYS = 21                # ...and not at all once it is this old
REVIEW_REPEAT_DAYS = 90                # one review request per customer in this time
REBOOK_MIN_GAP_DAYS, REBOOK_MAX_GAP_DAYS, REBOOK_DEFAULT_GAP_DAYS = 14, 90, 30
REBOOK_REPEAT_DAYS = 60
REBOOK_STALE_DAYS = 180                # after this it is win-back territory
VIP_ORDERS, VIP_WINDOW_DAYS = 5, 180
MAX_SENDS_PER_SWEEP = 25
NUDGE_AFTER_S = 10 * 60                # an order this long at the payment stage, unpaid, gets "we have your order"...
NUDGE_UNTIL_S = 3 * DAY                # ...and not at all once it is older than this
DEFAULT_TRUSTPILOT = "https://www.trustpilot.com/evaluate/kauli-forgemedia.com"
AUTOMATIONS = {
    "confirm": ("We have your order",
                "Emails a customer with no plan whose order has waited unpaid at the payment stage for 10 minutes.", True),
    "review": ("Review requests", "Asks customers for a Trustpilot review a few days after delivery.", False),
    "rebook": ("Come-back reminders", "Nudges a customer when their usual time between orders has passed.", False),
    "vip": ("Regulars", "Thanks customers with many orders and tells them what that means.", False),
    "first_upload": ("First-upload reminder",
                     "Emails a free sign-up about 3 days after they joined if they have not uploaded anything.", True),
    "pay_reminder": ("Payment reminders",
                     "Emails a customer once, hours after an unpaid order, with a link to finish.", True),
}
FIRST_UPLOAD_AFTER_HOURS = 72.0
AUTOMATED_NOTES = ("Recorded by Kauli", "Podcast episode")       # orders Kauli placed itself, not something a customer is waiting on


def register(app_module) -> None:
    global A
    A = app_module
    pay_reminder.A = app_module
    app_module.app.include_router(router)


# ------------------------------------------------------------------------------------------------ settings
def enabled(key: str) -> bool:
    default = AUTOMATIONS[key][2]
    raw = db.get_flag(f"lifecycle_{key}", None)
    return default if raw is None else raw == "1"


def trustpilot_url() -> str:
    url = (db.get_flag("trustpilot_review_url", "") or os.environ.get("TRUSTPILOT_REVIEW_URL", "") or "").strip()
    return url if _trustpilot_ok(url) else DEFAULT_TRUSTPILOT


def _trustpilot_ok(url: str) -> bool:
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme == "https" and (p.hostname or "").lower() in ("trustpilot.com", "www.trustpilot.com") and len(url) < 300


def _base() -> str:
    return (os.environ.get("KAULI_PUBLIC_BASE_URL", "") or "https://kauli-forgemedia.com").rstrip("/")


# ------------------------------------------------------------------------------------------------ the record of what was sent
def _record(user_id: str, kind: str, ref: str = "") -> bool:
    """True when this is the first time: the message is recorded before it is sent, so it can never go twice."""
    conn = db.get_conn()
    cur = conn.execute("INSERT OR IGNORE INTO lifecycle_messages (id, user_id, kind, ref, sent_at) VALUES (?, ?, ?, ?, ?)", (uuid.uuid4().hex, user_id, kind, ref, time.time()))
    conn.commit()
    conn.close()
    return bool(cur.rowcount)


def last_sent(user_id: str, kind: str) -> float:
    conn = db.get_conn()
    row = conn.execute("SELECT MAX(sent_at) FROM lifecycle_messages WHERE user_id = ? AND kind = ?", (user_id, kind)).fetchone()
    conn.close()
    return row[0] or 0


def _unsubscribed(u) -> bool:
    return bool(u["marketing_consent_at"] and not u["marketing_consent"])


def _name(u) -> str:
    return (u["display_name"] or u["email"].split("@")[0]).strip()


def _email(purpose: str, u, subject: str, lines: list[str], cta: str, link: str, unsubscribe: bool, extra_html: str = "") -> bool:
    if not mailer.email_configured():
        return False
    base = _base()
    name = _name(u)
    text = f"Hi {name},\n\n" + "\n\n".join(lines) + f"\n\n{link}\n\nKauli Team"
    inner = (f'<p style="margin:0 0 14px;">Hi {html.escape(name)},</p>' + "".join(f'<p style="margin:0 0 14px;">{html.escape(x)}</p>' for x in lines)
             + extra_html + '<p style="margin:0;">Kauli Team</p>')
    footer = None
    if unsubscribe:
        unsub = f"{base}/unsubscribe/{u['id']}"
        text += f"\n\nNo more of these emails: {unsub}"
        footer = f'<a href="{unsub}">Stop these emails</a>'
    try:
        ok, _detail = mailer.send_as(purpose, u["email"], subject, mailer.wrap_email_html(inner, title=subject, cta_text=cta, cta_url=link, footer_note=footer, base_url=base), text, tags=[f"lifecycle-{purpose}"])
        return bool(ok)
    except Exception:  # noqa: BLE001 - a message must never break whatever triggered it
        return False


# ------------------------------------------------------------------------------------------------ 1. we have your order
def _automated(order) -> bool:
    notes = (order["instr_notes"] or "") if "instr_notes" in order.keys() else ""
    return notes.startswith(AUTOMATED_NOTES)


def _on_a_plan(client) -> bool:
    """Whether this customer (or the team they belong to) has a plan in force, as opposed to paying per order."""
    from . import billing
    scope = db.get_team_owner_for_member(client["id"]) or client["id"]
    return billing.effective_plan(client, db.get_subscription_current(scope)) != "free"


def _paying_now(user_id: str, now: float) -> bool:
    """A payment started in the last few minutes: they are at the payment page this moment, so they are left alone."""
    conn = db.get_conn()
    try:
        row = conn.execute("SELECT 1 FROM payments WHERE user_id = ? AND status = 'pending' AND created_at > ? LIMIT 1",
                           (user_id, now - NUDGE_AFTER_S)).fetchone()
    finally:
        conn.close()
    return bool(row)


def order_received(order, now: float | None = None) -> bool:
    """"We have your order", for one order: only when its customer is not on a plan and it has sat unpaid at the payment
    stage for more than ten minutes (and not for days), they are not paying this moment, and they have not asked for no
    email. Once per order."""
    now = now or time.time()
    if not enabled("confirm") or _automated(order) or order["status"] != "pending_payment" or not (order["cost_usd"] or 0) > 0:
        return False
    waiting = now - (order["status_changed_at"] or order["created_at"] or now)
    if not NUDGE_AFTER_S < waiting <= NUDGE_UNTIL_S:
        return False
    client = db.get_user(order["client_id"])
    if pay_reminder.skip_reason(client) or _on_a_plan(client) or _paying_now(client["id"], now):
        return False
    if not _record(client["id"], "order_received", order["id"]):
        return False
    lines = ["Thanks. We have your order, and it is all set up."] + pay_reminder.lines_for(dict(order))
    return _email("orders", client, f"We have your order: {order['original_filename']}", lines, "Finish and start my order",
                  f"{_base()}/account/orders/{order['id']}/pay", unsubscribe=True)


def sweep_payment_nudge(base_url: str = "") -> int:
    """Run every few minutes: send "we have your order" to the orders that have just passed ten minutes unpaid."""
    if not enabled("confirm"):
        return 0
    now = time.time()
    conn = db.get_conn()
    try:
        rows = conn.execute("SELECT * FROM orders WHERE status = 'pending_payment' AND COALESCE(cost_usd, 0) > 0 "
                            "AND COALESCE(status_changed_at, created_at) BETWEEN ? AND ? "
                            "ORDER BY COALESCE(status_changed_at, created_at) LIMIT ?",
                            (now - NUDGE_UNTIL_S, now - NUDGE_AFTER_S, MAX_SENDS_PER_SWEEP * 4)).fetchall()
    finally:
        conn.close()
    sent = 0
    for order in rows:
        if sent >= MAX_SENDS_PER_SWEEP:
            break
        sent += 1 if order_received(order, now) else 0
    return sent


# ------------------------------------------------------------------------------------------------ 2. how did it go
def _delivered_at(o) -> float:
    return o["status_changed_at"] or o["updated_at"] or o["created_at"] or 0


def _delivered_orders(conn, since: float | None = None):
    rows = conn.execute("SELECT * FROM orders WHERE status IN ('ready_for_delivery', 'delivered') ORDER BY created_at").fetchall()
    return [r for r in rows if not _automated(r) and (since is None or _delivered_at(r) >= since)]


def review_candidates(now: float | None = None) -> list[dict]:
    """Customers whose latest delivery is old enough to ask about and recent enough to remember: chosen by timing alone."""
    now = now or time.time()
    conn = db.get_conn()
    try:
        owners = {u["id"]: u for u in site_analytics._owners(conn)}
        latest: dict[str, object] = {}
        for o in _delivered_orders(conn):
            latest[o["client_id"]] = o                                  # orders are in date order, so the last one wins
        asked = {r["user_id"]: r["m"] for r in conn.execute("SELECT user_id, MAX(sent_at) AS m FROM lifecycle_messages WHERE kind = 'review_request' GROUP BY user_id").fetchall()}
    finally:
        conn.close()
    out = []
    for uid, o in latest.items():
        u = owners.get(uid)
        if not u or _unsubscribed(u):
            continue
        age = now - _delivered_at(o)
        if age < REVIEW_AFTER_DAYS * DAY or age > REVIEW_WINDOW_DAYS * DAY or now - asked.get(uid, 0) < REVIEW_REPEAT_DAYS * DAY:
            continue
        out.append({"user": u, "order": o, "asked": asked.get(uid, 0)})
    out.sort(key=lambda c: _delivered_at(c["order"]))
    return out


def all_review_choices(now: float | None = None) -> list[dict]:
    """For the staff to pick from by hand: every customer with a delivery, newest first, with when they were last asked."""
    now = now or time.time()
    conn = db.get_conn()
    try:
        owners = {u["id"]: u for u in site_analytics._owners(conn)}
        latest: dict[str, object] = {}
        for o in _delivered_orders(conn):
            latest[o["client_id"]] = o
        asked = {r["user_id"]: r["m"] for r in conn.execute("SELECT user_id, MAX(sent_at) AS m FROM lifecycle_messages WHERE kind = 'review_request' GROUP BY user_id").fetchall()}
    finally:
        conn.close()
    rows = [{"user": owners[uid], "order": o, "asked": asked.get(uid, 0)} for uid, o in latest.items() if uid in owners]
    rows.sort(key=lambda c: _delivered_at(c["order"]), reverse=True)
    return rows[:200]


def send_review_request(u, order, force: bool = False) -> bool:
    """One review request. Skips someone who unsubscribed, or who was asked within the repeat window (unless force)."""
    if _unsubscribed(u) or (not force and time.time() - last_sent(u["id"], "review_request") < REVIEW_REPEAT_DAYS * DAY):
        return False
    if not _record(u["id"], "review_request", order["id"]):
        return False
    base = _base()
    private = (f'<p style="margin:0 0 14px;">If something was not right, please tell us first, '
               f'<a href="{base}/help" style="color:{mailer.BRAND_ACCENT};">here</a>, and we will put it right. '
               f'You are always welcome to leave your review as well.</p>')
    return _email("success", u, "How did we do?", [f"We delivered {order['original_filename']} for you a few days ago, and we would love to know how it went.",
                                                  "If you have a minute, an honest review on Trustpilot helps other people decide whether Kauli is right for them, and tells us what to improve."],
                  "Review Kauli on Trustpilot", trustpilot_url(), unsubscribe=True, extra_html=private)


# ------------------------------------------------------------------------------------------------ 3. time to come back
def rebook_gap_days(order_times: list[float]) -> int:
    """The customer's own rhythm: the typical gap between their orders, kept between two weeks and three months (a month for one order)."""
    times = sorted(order_times)
    gaps = [(b - a) / DAY for a, b in zip(times, times[1:]) if b - a > 0.5 * DAY]
    gap = statistics.median(gaps) if gaps else REBOOK_DEFAULT_GAP_DAYS
    return int(min(REBOOK_MAX_GAP_DAYS, max(REBOOK_MIN_GAP_DAYS, round(gap))))


def rebook_candidates(now: float | None = None) -> list[dict]:
    now = now or time.time()
    conn = db.get_conn()
    try:
        owners = {u["id"]: u for u in site_analytics._owners(conn)}
        per: dict[str, list] = {}
        for o in _delivered_orders(conn):
            per.setdefault(o["client_id"], []).append(o)
        busy = {r["client_id"] for r in conn.execute("SELECT DISTINCT client_id FROM orders WHERE status IN ('processing', 'queued', 'pending_payment', 'awaiting_review')").fetchall()}
        sent = {r["user_id"]: r["m"] for r in conn.execute("SELECT user_id, MAX(sent_at) AS m FROM lifecycle_messages WHERE kind = 'rebook' GROUP BY user_id").fetchall()}
    finally:
        conn.close()
    out = []
    for uid, orders in per.items():
        u = owners.get(uid)
        if not u or _unsubscribed(u) or uid in busy:
            continue
        last = max(o["created_at"] for o in orders)
        gap = rebook_gap_days([o["created_at"] for o in orders])
        quiet = (now - last) / DAY
        if gap <= quiet <= REBOOK_STALE_DAYS and now - sent.get(uid, 0) >= REBOOK_REPEAT_DAYS * DAY and sent.get(uid, 0) < last:
            out.append({"user": u, "gap": gap, "quiet": int(quiet), "orders": len(orders)})
    out.sort(key=lambda c: -c["quiet"])
    return out


def send_rebook(c: dict) -> bool:
    u = c["user"]
    if not _record(u["id"], "rebook", str(int(time.time() // DAY))):
        return False
    weeks = max(1, round(c["quiet"] / 7))
    return _email("success", u, "Got another recording?", [f"It has been about {weeks} week{'s' if weeks != 1 else ''} since your last project on Kauli, which is around when you usually come back.",
                                                           "If you have a new recording, you can upload it and have the transcript back in minutes. If something got in the way last time, just reply and tell us."],
                  "Start a new order", f"{_base()}/account", unsubscribe=True)


# ------------------------------------------------------------------------------------------------ 4. regulars
def vip_candidates(now: float | None = None) -> list[dict]:
    now = now or time.time()
    conn = db.get_conn()
    try:
        owners = {u["id"]: u for u in site_analytics._owners(conn)}
        counts: dict[str, int] = {}
        for o in _delivered_orders(conn, now - VIP_WINDOW_DAYS * DAY):
            counts[o["client_id"]] = counts.get(o["client_id"], 0) + 1
        already = {r["user_id"] for r in conn.execute("SELECT user_id FROM lifecycle_messages WHERE kind = 'vip'").fetchall()}
    finally:
        conn.close()
    return sorted(({"user": owners[uid], "orders": n} for uid, n in counts.items() if n >= VIP_ORDERS and uid in owners and uid not in already and not _unsubscribed(owners[uid])),
                  key=lambda c: -c["orders"])


def vip_members() -> list:
    conn = db.get_conn()
    rows = conn.execute("SELECT u.id, u.email, u.display_name, m.sent_at FROM lifecycle_messages m JOIN users u ON u.id = m.user_id WHERE m.kind = 'vip' ORDER BY m.sent_at DESC").fetchall()
    conn.close()
    return rows


def send_vip(c: dict) -> bool:
    u = c["user"]
    if not _record(u["id"], "vip", ""):
        return False
    return _email("success", u, "You are one of our regulars", [f"You have had {c['orders']} projects delivered by Kauli in the last few months, and we noticed. Thank you.",
                                                               "From now on your messages to us are read first, and we will tell you about new things before we tell everyone else.",
                                                               "If there is something you wish Kauli did, reply to this email. It comes straight to a person on the team."],
                  "Open my account", f"{_base()}/account/home", unsubscribe=True)


# ---------------------------------------------------------------------- 5. your free minutes are waiting
FIRST_UPLOAD_LINES = [
    "Noticed you signed up for Kauli but haven't uploaded anything yet - "
    "your {free} free minutes are still sitting there unused.",
    "No pressure at all, just wanted to check if anything's unclear or in the way. Happy to walk you through it - "
    "just reply to this email.",
]


def first_upload_skip_reason(u) -> str:
    """Why this sign-up must not get the first-upload reminder, or '' when they can. Someone who never answered the
    marketing question is still reminded (it is about the account they just made, sent once); someone who
    unsubscribed never is."""
    keys = u.keys()
    if u["role"] != "client":
        return "not a customer"
    if ("is_internal" in keys and u["is_internal"]) or ("is_guest" in keys and u["is_guest"]):
        return "internal, test or guest account"
    if "account_status" in keys and u["account_status"] == "closed":
        return "account closed"
    if _unsubscribed(u):
        return "unsubscribed"
    if db.has_onboarding_message(u["id"], "inactivity_nudge"):
        return "already sent"
    return ""


def first_upload_candidates() -> list:
    """Sign-ups past the waiting time with no order of any kind, who may be emailed."""
    due = db.clients_needing_activation_nudge(threshold_hours=FIRST_UPLOAD_AFTER_HOURS)
    return [u for u in due if not first_upload_skip_reason(u)]


def send_first_upload(u, base_url: str = "") -> bool:
    """The reminder, saved in the onboarding queue and the customer's Notes and sent from Kauli Customer Success with a
    way to stop these emails. False when this person must not get it."""
    if first_upload_skip_reason(u):
        return False
    base = (base_url or _base()).rstrip("/")
    free = f"{A.billing.FREE_MINUTES_PER_MONTH:.0f}"
    lines = [x.format(free=free) for x in FIRST_UPLOAD_LINES]
    unsub = f"{base}/unsubscribe/{u['id']}"
    text = (f"Hi {_name(u)},\n\n" + "\n\n".join(lines)
            + f"\n\nTalk soon,\n{A.TEAM_NAME}\n\nNo more of these emails: {unsub}")
    reply = f'<a href="mailto:{A.CONTACT_EMAIL}" style="color:{mailer.BRAND_ACCENT};">reply</a>'
    inner = (f'<p style="margin:0 0 14px;">Hi {html.escape(_name(u))},</p>'
             f'<p style="margin:0 0 14px;">{html.escape(lines[0])}</p>'
             f'<p style="margin:0 0 14px;">{html.escape(lines[1]).replace("just reply", "just " + reply)}</p>'
             f'<p style="margin:0;">Talk soon,<br>{A.TEAM_NAME}</p>')
    page = mailer.wrap_email_html(inner, title="Your free minutes are waiting", cta_text="Upload your first file free",
                                  cta_url=f"{base}/account",
                                  footer_note=f'<a href="{unsub}">Stop these emails</a>', base_url=base)
    subject = "Still thinking it over?"
    message_id = db.queue_onboarding_message(u["id"], "inactivity_nudge", subject, text)
    if mailer.email_configured():
        ok, detail = mailer.send_as("success", u["email"], subject, page, text, tags=["lifecycle-first-upload"])
        db.set_onboarding_message_email_result(message_id, ok, detail)
    db.set_onboarding_status(u["id"], "nudged")
    db.append_client_staff_note(u["id"], "First-upload reminder emailed (nothing uploaded since joining): " + subject)
    return True


def sweep_first_upload(base_url: str = "") -> int:
    """Run hourly, so a new sign-up never waits for the once-a-day sweep. Does nothing while staff have it off."""
    if not enabled("first_upload"):
        return 0
    return sum(1 for u in first_upload_candidates()[:MAX_SENDS_PER_SWEEP] if send_first_upload(u, base_url))


# ------------------------------------------------------------------------------------------------ the sweep
def sweep_once() -> dict:
    sent = {"review": 0, "rebook": 0, "vip": 0}
    if enabled("review"):
        for c in review_candidates()[:MAX_SENDS_PER_SWEEP]:
            sent["review"] += 1 if send_review_request(c["user"], c["order"]) else 0
    if enabled("rebook"):
        for c in rebook_candidates()[:MAX_SENDS_PER_SWEEP]:
            sent["rebook"] += 1 if send_rebook(c) else 0
    if enabled("vip"):
        for c in vip_candidates()[:MAX_SENDS_PER_SWEEP]:
            sent["vip"] += 1 if send_vip(c) else 0
    return sent


# ------------------------------------------------------------------------------------------------ staff
def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


def _back(kind: str, text: str):
    return RedirectResponse(f"/staff/lifecycle?{kind}={quote(text)}", status_code=303)


@router.get("/staff/lifecycle", response_class=HTMLResponse)
def staff_page(request: Request):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    conn = db.get_conn()
    log = conn.execute("SELECT m.kind, m.sent_at, u.email FROM lifecycle_messages m LEFT JOIN users u ON u.id = m.user_id ORDER BY m.sent_at DESC LIMIT 40").fetchall()
    conn.close()
    return A.templates.TemplateResponse(request, "staff_lifecycle.html", {
        "user": user, "theme": "dark", "automations": [{"key": k, "title": v[0], "text": v[1], "on": enabled(k)} for k, v in AUTOMATIONS.items()],
        "trustpilot": trustpilot_url(), "trustpilot_default": trustpilot_url() == DEFAULT_TRUSTPILOT, "senders": mailer.SENDERS,
        "first_upload_due": first_upload_candidates(), "review_due": review_candidates(), "choices": all_review_choices(), "rebook_due": rebook_candidates(), "vip_due": vip_candidates(), "vips": vip_members(), "pay_due": pay_reminder.candidates(),
        "log": log, "limits": {"after": REVIEW_AFTER_DAYS, "window": REVIEW_WINDOW_DAYS, "repeat": REVIEW_REPEAT_DAYS, "vip_orders": VIP_ORDERS, "vip_days": VIP_WINDOW_DAYS},
        "email_ready": mailer.email_configured(), "notice": request.query_params.get("notice"), "error": request.query_params.get("error")})


@router.post("/staff/lifecycle/switch")
def staff_switch(request: Request, key: str = Form(""), on: str = Form("0")):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    if key not in AUTOMATIONS:
        return _back("error", "Unknown automation.")
    db.set_flag(f"lifecycle_{key}", "1" if on == "1" else "0", by=user["id"])
    return _back("notice", f"{AUTOMATIONS[key][0]} are now {'on' if on == '1' else 'off'}.")


@router.post("/staff/lifecycle/trustpilot")
def staff_trustpilot(request: Request, url: str = Form("")):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    url = url.strip()
    if url and not _trustpilot_ok(url):
        return _back("error", "That is not a Trustpilot address. It should start with https://www.trustpilot.com/")
    db.set_flag("trustpilot_review_url", url, by=user["id"])
    return _back("notice", "Review link saved." if url else "Back to the standard review link.")


@router.post("/staff/lifecycle/test")
def staff_test(request: Request, kind: str = Form("review")):
    """Send one sample to the staff member's own address, so they see exactly what a customer would."""
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    me = dict(user)
    me["marketing_consent_at"], me["marketing_consent"] = None, 1
    me["display_name"] = me.get("display_name") or "there"
    sample = {"filename": "Sample recording.mp3", "id": "sample"}
    if kind == "first_upload":
        free = f"{A.billing.FREE_MINUTES_PER_MONTH:.0f}"
        ok = _email("success", me, "Still thinking it over?", [x.format(free=free) for x in FIRST_UPLOAD_LINES],
                    "Upload your first order for free", f"{_base()}/account", unsubscribe=True)
    elif kind == "pay_reminder":
        order = {"id": "sample", "original_filename": sample["filename"], "cost_usd": 4.2}
        ok = _email("success", me, pay_reminder.SUBJECT, pay_reminder.lines_for(order), "Finish and start my order",
                    f"{_base()}/account", unsubscribe=True)
    elif kind == "review":
        ok = _email("success", me, "How did we do?", [f"We delivered {sample['filename']} for you a few days ago, and we would love to know how it went.",
                                                     "If you have a minute, an honest review on Trustpilot helps other people decide whether Kauli is right for them, and tells us what to improve."],
                    "Review Kauli on Trustpilot", trustpilot_url(), unsubscribe=True,
                    extra_html=f'<p style="margin:0 0 14px;">If something was not right, please tell us first, <a href="{_base()}/help">here</a>, and we will put it right. You are always welcome to leave your review as well.</p>')
    elif kind == "rebook":
        ok = _email("success", me, "Got another recording?", ["It has been about 4 weeks since your last project on Kauli, which is around when you usually come back.",
                                                              "If you have a new recording, you can upload it and have the transcript back in minutes."], "Start a new order", f"{_base()}/account", unsubscribe=True)
    elif kind == "vip":
        ok = _email("success", me, "You are one of our regulars", ["You have had 5 projects delivered by Kauli in the last few months, and we noticed. Thank you.",
                                                                  "From now on your messages to us are read first, and we will tell you about new things before we tell everyone else."], "Open my account", f"{_base()}/account/home", unsubscribe=True)
    else:
        order = {"id": "sample", "original_filename": sample["filename"], "cost_usd": 4.2}
        ok = _email("orders", me, f"We have your order: {sample['filename']}",
                    ["Thanks. We have your order, and it is all set up."] + pay_reminder.lines_for(order),
                    "Finish and start my order", f"{_base()}/account", unsubscribe=True)
    return _back("notice" if ok else "error", f"A sample was sent to {user['email']}." if ok else "The sample could not be sent. Check that email is set up.")


@router.post("/staff/lifecycle/review-selected")
async def staff_review_selected(request: Request):
    """Send the review request to the customers staff ticked."""
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    form = await request.form()
    ids = [v for v in form.getlist("customer") if isinstance(v, str)][:50]
    if not ids:
        return _back("error", "Tick at least one customer.")
    chosen = {c["user"]["id"]: c for c in all_review_choices()}
    sent = skipped = 0
    for uid in ids:
        c = chosen.get(uid)
        if c and send_review_request(c["user"], c["order"]):
            sent += 1
        else:
            skipped += 1
    return _back("notice", f"Sent {sent} review request(s)." + (f" {skipped} skipped: unsubscribed, asked in the last {REVIEW_REPEAT_DAYS} days, or not found." if skipped else ""))


@router.post("/staff/lifecycle/send-due")
def staff_send_due(request: Request, kind: str = Form("review")):
    """Send now what the automatic version would send on its next run, without turning the automation on."""
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    n = 0
    if kind == "review":
        n = sum(1 for c in review_candidates()[:MAX_SENDS_PER_SWEEP] if send_review_request(c["user"], c["order"]))
    elif kind == "rebook":
        n = sum(1 for c in rebook_candidates()[:MAX_SENDS_PER_SWEEP] if send_rebook(c))
    elif kind == "vip":
        n = sum(1 for c in vip_candidates()[:MAX_SENDS_PER_SWEEP] if send_vip(c))
    elif kind == "first_upload":
        n = sum(1 for u in first_upload_candidates()[:MAX_SENDS_PER_SWEEP] if send_first_upload(u))
    elif kind == "pay_reminder":
        n = sum(1 for c in pay_reminder.candidates()[:MAX_SENDS_PER_SWEEP] if pay_reminder.send(c))
    else:
        return _back("error", "Unknown message.")
    return _back("notice", f"Sent {n} message(s).")
