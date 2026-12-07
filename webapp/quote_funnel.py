"""The quote request in two steps: the email first, saved as a lead at once, then the project details.

Someone who stops after the first step is still in the CRM. They get one reminder after an hour (the form says so),
staff are told, and nothing more is sent.
"""
from __future__ import annotations

import html
import os
import time

from itsdangerous import BadData, URLSafeTimedSerializer

from . import db, mailer, notifications

COOKIE = "kauli_quote"
COOKIE_DAYS = 7
REMIND_AFTER_S = 3600
STOP_REMINDING_AFTER_S = 3 * 86400
REUSE_S = 30 * 86400
NO_NAME = "(name not given yet)"
SCHEMA = """
CREATE TABLE IF NOT EXISTS quote_drafts (
    lead_id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT '',
    wants_demo TEXT NOT NULL DEFAULT '',
    started_at REAL NOT NULL,
    completed_at REAL,
    reminded_at REAL
);
"""


def _query(sql: str, args: tuple = (), write: bool = False) -> list[dict]:
    conn = db.get_conn()
    try:
        conn.executescript(SCHEMA)                 # CREATE IF NOT EXISTS: costs nothing once it is there
        rows = [dict(r) for r in conn.execute(sql, args).fetchall()]
        if write:
            conn.commit()
        return rows
    finally:
        conn.close()


def _open(where: str, args: tuple) -> dict | None:
    rows = _query(f"SELECT * FROM quote_drafts WHERE completed_at IS NULL AND {where} ORDER BY started_at DESC", args)
    return rows[0] if rows else None


def start(email: str, level: str, wants_demo: str, personal: bool) -> str:
    """Record the person now. The same address coming back to an unfinished request keeps its one lead."""
    draft = _open("email = ? AND started_at > ?", (email, time.time() - REUSE_S))
    if draft:
        _query("UPDATE quote_drafts SET level = ?, wants_demo = ? WHERE lead_id = ?",
               (level, wants_demo, draft["lead_id"]), write=True)
        return draft["lead_id"]
    lead_id = db.create_lead(NO_NAME, email, None, None, "Started a dubbing quote request; the project details "
                             "are not filled in yet.", None, source="dubbing", personal_email_flag=personal)
    _query("INSERT INTO quote_drafts (lead_id, email, level, wants_demo, started_at) VALUES (?, ?, ?, ?, ?)",
           (lead_id, email, level, wants_demo, time.time()), write=True)
    db.notify_all_staff("lead", f"Dubbing quote started by {email}", link=f"/staff/leads/{lead_id}")
    return lead_id


def _serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt="quote-draft")


def remember(response, request, secret: str, lead_id: str) -> None:
    """Keep which request this browser is filling in, out of the address bar."""
    response.set_cookie(COOKIE, _serializer(secret).dumps(lead_id), max_age=COOKIE_DAYS * 86400, path="/dubbing",
                        httponly=True, samesite="lax",
                        secure=request.url.hostname not in ("localhost", "127.0.0.1", "testserver"))


def forget(response) -> None:
    response.delete_cookie(COOKIE, path="/dubbing")


def current(request, secret: str) -> dict | None:
    """The unfinished request this browser started, or None."""
    try:
        lead_id = _serializer(secret).loads(request.cookies.get(COOKIE) or "", max_age=COOKIE_DAYS * 86400)
    except BadData:
        return None
    return _open("lead_id = ?", (lead_id,))


def complete(lead_id: str, values: dict) -> None:
    """Fill the lead in with what the second step said."""
    names = ", ".join(f"{name} = ?" for name in values)
    conn = db.get_conn()
    try:
        conn.execute(f"UPDATE leads SET {names} WHERE id = ?", (*values.values(), lead_id))
        conn.commit()
    finally:
        conn.close()
    _query("UPDATE quote_drafts SET completed_at = ?, email = ? WHERE lead_id = ?",
           (time.time(), values["email"], lead_id), write=True)


def _remind(draft: dict, base: str, contact: str) -> None:
    link = f"{base}/dubbing/quote"
    if mailer.email_configured():
        inner = ("<p>You started a dubbing quote request with Kauli and did not finish it.</p>"
                 f"<p>Finish it in a minute, or write to {html.escape(contact)} with your languages, the length of "
                 "each video and when you need it.</p>"
                 "<p>If this was not you, ignore this message. We will not send another reminder.</p>")
        mailer.send_as("team", draft["email"], "Finish your dubbing request",
                       mailer.wrap_email_html(inner, title="Finish your dubbing request",
                                              cta_text="Finish your request", cta_url=link, signoff="Kauli Team"))
    notifications.notify_staff(f"Unfinished dubbing request: {draft['email']}",
                               f"{html.escape(draft['email'])} started a dubbing quote and did not finish. "
                               f"Worth a personal follow-up.\n\n{base}/staff/leads/{draft['lead_id']}")


def follow_up(contact: str, now: float | None = None) -> int:
    """One reminder for each request left unfinished for an hour. Returns how many were reminded."""
    now = now or time.time()
    base = os.environ.get("KAULI_PUBLIC_BASE_URL", "").rstrip("/")
    if not base:                                      # without our public address the link would be broken
        return 0
    rows = _query("SELECT * FROM quote_drafts WHERE completed_at IS NULL AND reminded_at IS NULL "
                  "AND started_at BETWEEN ? AND ?", (now - STOP_REMINDING_AFTER_S, now - REMIND_AFTER_S))
    for draft in rows:                                # marked first: a failure must never turn into repeat emails
        _query("UPDATE quote_drafts SET reminded_at = ? WHERE lead_id = ?", (now, draft["lead_id"]), write=True)
        _remind(draft, base, contact)
    return len(rows)
