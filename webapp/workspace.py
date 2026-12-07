"""The Workspace tab: the tools you connect, the team, the files and notes everyone shares, and what just happened.

  Integrations   the meeting tools and cloud drives, each marked Available or Coming soon from what is switched on
  Team           the people on the account, an invite box, and the invites still waiting, each with a Resend button
  Shared files   the newest recordings anyone on the team uploaded
  Shared notes   the newest notes, and a Create button
  Quick actions  upload, record, write a note, invite someone
  Recent activity what happened lately, newest first: files uploaded, transcripts finished, people joining, notes saved

Inviting is one function (invite) used by this page and by Settings, so both give the same answers and the same
limits: ten invites in ten minutes, only the account owner, no duplicates, a real email address. The invite email is
sent here too (send_invite), and Resend sends it again for an invite that has not been accepted.
"""
from __future__ import annotations

import html
import time
from datetime import datetime
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import account_hub, db, mailer, rate_limit, sudo_mode
from .display import short_name

router = APIRouter()
A = None
SHOWN = 4                                   # files and notes shown in their cards
FEED = 6                                    # events shown under Recent activity
VIDEO = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".3gp")
TILES = [("Zoom", "zoom.svg", "meeting"), ("Microsoft Teams", "microsoftteams.svg", "meeting"),
         ("Google Meet", "googlemeet.svg", "meeting"), ("Dropbox", "dropbox.svg", "dropbox"),
         ("Google Drive", "googledrive.svg", "gdrive"), ("OneDrive", "microsoftonedrive.svg", "onedrive")]


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


# ---------------------------------------------------------------------------------------------------- words
def relative(ts, now: float | None = None) -> str:
    """"just now", "2 minutes ago", "1 hour ago", "yesterday", "3 days ago", then the date."""
    seconds = max(0.0, (now or time.time()) - float(ts or 0))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        n = int(seconds // 60)
        return f"{n} minute{'s' if n != 1 else ''} ago"
    if seconds < 86400:
        n = int(seconds // 3600)
        return f"{n} hour{'s' if n != 1 else ''} ago"
    days = int(seconds // 86400)
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"{days} days ago"
    return datetime.fromtimestamp(float(ts)).strftime("%b %d")


def when(ts) -> str:
    return datetime.fromtimestamp(account_hub._epoch(ts)).strftime("%b %d, %H:%M")


# ------------------------------------------------------------------------------------------------ inviting
def send_invite(request: Request, user, email: str) -> bool:
    """The invite email. Never raises: the invite row is what counts, acceptance is checked at sign-in regardless."""
    try:
        name = html.escape(user["display_name"] or user["email"])
        inner = (f"<p>{name} invited you to their Kauli account, so you can see and manage the same orders and "
                 f"billing together.</p><p>Sign up or log in with this email address ({html.escape(email)}) to "
                 "accept.</p>")
        base = str(request.base_url)
        page = mailer.wrap_email_html(inner, title="You are invited to a Kauli team", cta_text="Accept the invitation",
                                      cta_url=base.rstrip("/") + "/login", base_url=base, signoff="Kauli Team")
        subject = f"{user['display_name'] or 'A Kauli client'} invited you to their team"
        return bool(mailer.send_as("team", email, subject, page)[0])
    except Exception:  # noqa: BLE001
        return False


def _allowed(user) -> str | None:
    """Why this person may not invite right now, or None."""
    if user["client_scope_id"] != user["id"]:
        return "Only the account owner can invite or remove people."
    ok, retry = rate_limit.check(f"invite:{user['id']}", limit=10, window_s=600)
    return None if ok else f"Too many invites - try again in {retry // 60 + 1} minute(s)."


def invite(request: Request, user, email: str) -> tuple[bool, str]:
    """(worked, what to tell them): checks the owner, the limit and the address, records the invite and emails it."""
    problem = _allowed(user)
    if problem:
        return False, problem
    email = (email or "").strip().lower()
    if not email or "@" not in email:
        return False, "Enter a real email address."
    if email == user["email"].strip().lower():
        return False, "That's your own email."
    if any(m["invited_email"] == email for m in db.list_team_members(user["id"])):
        return False, "Already invited."
    db.create_team_invite(user["id"], email)
    send_invite(request, user, email)
    return True, "Invite sent."


def resend(request: Request, user, member_id: str) -> tuple[bool, str]:
    """Send an invite that has not been accepted yet one more time."""
    problem = _allowed(user)
    if problem:
        return False, problem
    row = next((m for m in db.list_team_members(user["id"]) if m["id"] == member_id and m["status"] == "pending"), None)
    if not row:
        return False, "That invite is no longer waiting."
    send_invite(request, user, row["invited_email"])
    return True, f"Invite sent again to {row['invited_email']}."


# ----------------------------------------------------------------------------------------------- what is shown
def tiles() -> list[dict]:
    """The integration tiles: a meeting tool is Available when the meeting assistant is on, a drive when it has keys."""
    out = []
    state = A.templates.env.globals["integration_state"]
    for name, logo, key in TILES:
        live = A.meeting_bot.configured() if key == "meeting" else state(key) == "live"
        out.append({"name": name, "logo": f"/static/integrations/{logo}", "live": bool(live)})
    return out


def file_kind(name: str) -> str:
    return "video" if (name or "").lower().endswith(VIDEO) else "audio"


def activity(owner_id: str, orders, members, notes, now: float | None = None) -> list[dict]:
    """What happened lately, newest first: [{kind, title, detail, when, href}]."""
    now = now or time.time()
    events = []
    for o in orders[:20]:
        link = f"/account/orders/{o['id']}"
        name = short_name(o["original_filename"])
        events.append((o["created_at"], "upload", "File uploaded", name, link))
        if o["status"] in ("ready_for_delivery", "delivered"):
            events.append((o["status_changed_at"] or o["created_at"], "done", "Transcript completed", name, link))
    for m in members:
        if m["status"] == "accepted" and m["accepted_at"]:
            who = m["member_name"] or m["invited_email"]
            events.append((m["accepted_at"], "member", "Team member added", who, "/account/workspace"))
        elif m["status"] == "pending":
            events.append((m["invited_at"], "invite", "Invite sent", m["invited_email"], "/account/workspace"))
    for n in notes:
        events.append((account_hub._epoch(n["updated_at"]), "note", "Note saved", n["title"],
                       f"/account/notes?id={n['id']}"))
    events.sort(key=lambda e: e[0] or 0, reverse=True)
    return [{"kind": k, "title": t, "detail": d, "when": relative(ts, now), "href": h}
            for ts, k, t, d, h in events[:FEED]]


def page_context(user) -> dict:
    owner_id = user["client_scope_id"]
    owner = db.get_user(owner_id) or user
    everyone = [m for m in db.list_team_members(owner_id) if m["status"] != "removed"]
    orders = [o for o in db.list_orders_for_client(owner_id) if o["status"] != "deleted"]
    conn = db.get_conn()
    try:
        notes = conn.execute("SELECT id, title, updated_at, author_id FROM notes WHERE client_id = ? "
                             "ORDER BY updated_at DESC LIMIT 20", (owner_id,)).fetchall()
    finally:
        conn.close()
    return {"owner": owner, "everyone": everyone, "waiting": [m for m in everyone if m["status"] == "pending"],
            "joined": [m for m in everyone if m["status"] == "accepted"], "orders": orders[:SHOWN],
            "notes": notes[:SHOWN], "tiles": tiles(), "feed": activity(owner_id, orders, everyone, notes),
            "is_owner": account_hub._owner(user), "file_kind": file_kind, "when": when}


# ----------------------------------------------------------------------------------------------------- pages
@router.get("/account/workspace", response_class=HTMLResponse)
def workspace_page(request: Request, members_page: int = 1, notice: str | None = None, error: str | None = None):
    user = account_hub._client(request)
    if not user:
        return account_hub._to_login(request)
    ctx = page_context(user)
    members_page, members_pages, members = A._paginate(ctx["joined"], members_page, A.LIST_PAGE_SIZE - 1)
    return account_hub._render(request, "account_workspace.html", user, members=members, members_page=members_page,
                               members_pages=members_pages, notice=notice, error=error, **ctx)


def _back(ok: bool, message: str) -> RedirectResponse:
    key = "notice" if ok else "error"
    return RedirectResponse(f"/account/workspace?{key}={quote_plus(message)}#team", status_code=303)


@router.post("/account/workspace/invite", dependencies=[Depends(sudo_mode.required)])
def workspace_invite(request: Request, email: str = Form("")):
    user = account_hub._client(request)
    return _back(*invite(request, user, email)) if user else account_hub._to_login(request)


@router.post("/account/workspace/resend", dependencies=[Depends(sudo_mode.required)])
def workspace_resend(request: Request, member_id: str = Form(...)):
    user = account_hub._client(request)
    return _back(*resend(request, user, member_id)) if user else account_hub._to_login(request)


@router.post("/account/workspace/remove", dependencies=[Depends(sudo_mode.required)])
def workspace_remove(request: Request, member_id: str = Form(...)):
    """Take someone off the account, or cancel an invite that is still waiting. Owner only."""
    user = account_hub._client(request)
    if not user:
        return account_hub._to_login(request)
    if not account_hub._owner(user):
        return _back(False, "Only the account owner can invite or remove people.")
    db.remove_team_member(user["id"], member_id)
    return _back(True, "Removed.")
