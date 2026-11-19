"""Reporting content: anyone can tell us a shared page or an upload is illegal, infringes copyright, is harmful, or
exposes someone's private information, and staff act on it.

Why it exists: customers can share a transcript or a video with a public link, and anyone can upload a recording
without an account. A host that lets people put content online needs a way to hear about content that must come
down, and a record of what it did and when (copyright notices, and the Kenyan and US rules on unlawful content).

  GET  /report                      the form (a link to the page, what is wrong, details, who is reporting)
  POST /report                      saves the report, emails the team, shows a reference number
  GET  /staff/reports               staff: every report, newest first, open ones on top
  POST /staff/reports/{id}/status   staff: mark a report in review, removed (with what was done) or rejected

The table is created here, so this module needs nothing from db.py. A report is limited to 5 per address per hour.
Staff take content down with the tools they already have (the order's share switch, or deleting the order); the
status records the decision.
"""
from __future__ import annotations

import html
import secrets
import time

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, mailer, rate_limit

router = APIRouter()
A = None

REASONS = {
    "copyright": "It uses my copyrighted work without permission",
    "illegal": "It is illegal (for example child abuse, terrorism, or incitement to violence)",
    "harmful": "It is abusive, threatening or harassing",
    "privacy": "It exposes someone's private information or a recording made without consent",
    "other": "Something else",
}
STATUSES = ("open", "in_review", "removed", "rejected")
_SCHEMA = """CREATE TABLE IF NOT EXISTS content_reports (
    id TEXT PRIMARY KEY, created_at REAL NOT NULL, url TEXT NOT NULL, reason TEXT NOT NULL, details TEXT NOT NULL,
    reporter_name TEXT, reporter_email TEXT NOT NULL, reporter_ip TEXT, status TEXT NOT NULL DEFAULT 'open',
    action_note TEXT, handled_by TEXT, handled_at REAL)"""


def register(app_module) -> None:
    global A
    A = app_module
    ensure_table()
    app_module.app.include_router(router)


def ensure_table() -> None:
    _conn().close()


def _conn():
    """A connection with the table in place (created on first use, so a fresh or test database works too)."""
    conn = db.get_conn()
    conn.execute(_SCHEMA)
    return conn


def _problem(url: str, reason: str, details: str, email: str) -> str | None:
    if not url.strip() or len(url) > 600:
        return "Please paste the link to the page (or the order reference) you are reporting."
    if reason not in REASONS:
        return "Please choose what is wrong."
    if len(details.strip()) < 10 or len(details) > 5000:
        return "Please say in a sentence or two what is wrong (up to 5,000 characters)."
    if "@" not in email or len(email) > 254 or any(c in email for c in " <>\r\n"):
        return "Please give an email address so we can tell you what we did."
    return None


def save(url: str, reason: str, details: str, name: str, email: str, ip: str) -> str:
    report_id = "R" + secrets.token_hex(4).upper()
    conn = _conn()
    try:
        row = (report_id, time.time(), url.strip(), reason, details.strip(), name.strip()[:120], email.strip(), ip)
        conn.execute("INSERT INTO content_reports (id, created_at, url, reason, details, reporter_name, "
                     "reporter_email, reporter_ip) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
        conn.commit()
    finally:
        conn.close()
    return report_id


def _tell_the_team(report_id: str, url: str, reason: str, details: str, email: str) -> None:
    body = (f"<p>New content report <b>{report_id}</b>: {html.escape(REASONS[reason])}</p>"
            f"<p>Link: {html.escape(url)}<br>From: {html.escape(email)}</p><p>{html.escape(details)}</p>"
            f"<p>Open it in Staff &gt; Reports.</p>")
    mailer.send_email(A.CONTACT_EMAIL, f"Content report {report_id}", body, tags=["content-report"])


@router.get("/report", response_class=HTMLResponse)
def report_form(request: Request, url: str = ""):
    return A.templates.TemplateResponse(request, "content_report.html", {
        **A._marketing_context(home="/", market=A._display_market(request)), "user": None, "reasons": REASONS,
        "form": {"url": url[:600]}, "error": None, "done": None})


@router.post("/report", response_class=HTMLResponse)
def report_send(request: Request, url: str = Form(""), reason: str = Form(""), details: str = Form(""),
                name: str = Form(""), email: str = Form(""), website: str = Form("")):
    ctx = {**A._marketing_context(home="/", market=A._display_market(request)), "user": None, "reasons": REASONS,
           "form": {"url": url, "reason": reason, "details": details, "name": name, "email": email}, "done": None}
    ip = rate_limit.client_ip(request)
    ok, _ = rate_limit.check(f"content-report:{ip}", 5, 3600)
    error = None if ok else "Too many reports from here in the last hour. Please email us instead."
    error = error or _problem(url, reason, details, email)
    if website:                                    # a field people never see: only a bot fills it in
        error = None
        ctx["done"] = "R" + secrets.token_hex(4).upper()
    elif not error:
        ctx["done"] = save(url, reason, details, name, email, ip)
        _tell_the_team(ctx["done"], url, reason, details, email)
    ctx["error"] = error
    return A.templates.TemplateResponse(request, "content_report.html", ctx, status_code=400 if error else 200)


def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


@router.get("/staff/reports", response_class=HTMLResponse)
def staff_reports(request: Request):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    conn = _conn()
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM content_reports ORDER BY status IN ('removed', 'rejected'), created_at DESC LIMIT 300")]
    finally:
        conn.close()
    return A.templates.TemplateResponse(request, "staff_reports.html", {
        "user": user, "theme": "dark", "rows": rows, "reasons": REASONS, "statuses": STATUSES})


@router.post("/staff/reports/{report_id}/status")
def staff_report_status(request: Request, report_id: str, status: str = Form(...), note: str = Form("")):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if status in STATUSES:
        conn = _conn()
        try:
            conn.execute("UPDATE content_reports SET status = ?, action_note = ?, handled_by = ?, handled_at = ? "
                         "WHERE id = ?", (status, note.strip()[:2000], user["email"], time.time(), report_id))
            conn.commit()
        finally:
            conn.close()
    return RedirectResponse("/staff/reports", status_code=303)
