"""The Workspace tab: integrations, team (invite, Resend, remove), shared files and notes, quick actions, activity."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401


def _sent(env):
    """Capture the emails the Workspace sends instead of sending them."""
    from webapp import mailer
    sent = []

    def fake(kind, to, subject, html, text=None, **kw):
        sent.append((to, subject))
        return True

    env.monkeypatch.setattr(mailer, "send_as", fake)
    return sent


def _team(env):
    return env.db.list_team_members("u1")


def test_the_page_has_every_section_from_the_design(env):
    page = env.client.get("/account/workspace").text
    for text in ("Work on transcripts together", "Integrations", "Connect a tool", "Team", "Shared files",
                 "Shared notes", "Quick actions", "Recent activity", 'href="/settings?tab=team"',
                 'action="/account/workspace/invite"'):
        assert text in page, text
    for tile in ("Zoom", "Microsoft Teams", "Google Meet", "Dropbox", "Google Drive", "OneDrive"):
        assert tile in page, tile


def test_inviting_records_the_invite_emails_it_and_shows_it_waiting_with_resend(env):
    sent = _sent(env)
    r = env.client.post("/account/workspace/invite", data={"email": "  Sara@Company.com "})
    assert r.status_code == 303 and "notice=" in r.headers["location"]
    assert [(m["invited_email"], m["status"]) for m in _team(env)] == [("sara@company.com", "pending")]
    assert sent and sent[0][0] == "sara@company.com"
    page = env.client.get("/account/workspace").text
    assert "sara@company.com" in page and "Pending" in page and 'action="/account/workspace/resend"' in page


def test_bad_duplicate_and_own_addresses_are_refused_with_a_reason(env):
    _sent(env)
    for email, reason in (("nonsense", "real email"), ("client@example.com", "your own"), ("", "real email")):
        r = env.client.post("/account/workspace/invite", data={"email": email})
        assert "error=" in r.headers["location"] and reason.replace(" ", "+") in r.headers["location"], email
    env.client.post("/account/workspace/invite", data={"email": "a@b.co"})
    again = env.client.post("/account/workspace/invite", data={"email": "a@b.co"})
    assert "Already+invited" in again.headers["location"] and len(_team(env)) == 1


def test_resend_emails_a_waiting_invite_again_and_only_a_waiting_one(env):
    sent = _sent(env)
    env.client.post("/account/workspace/invite", data={"email": "a@b.co"})
    member = _team(env)[0]
    r = env.client.post("/account/workspace/resend", data={"member_id": member["id"]})
    assert "notice=" in r.headers["location"] and len(sent) == 2 and sent[1][0] == "a@b.co"
    r = env.client.post("/account/workspace/resend", data={"member_id": "nope"})
    assert "error=" in r.headers["location"] and len(sent) == 2
    env.db.remove_team_member("u1", member["id"])
    r = env.client.post("/account/workspace/resend", data={"member_id": member["id"]})
    assert "error=" in r.headers["location"] and len(sent) == 2


def test_cancelling_an_invite_removes_it_from_the_page(env):
    _sent(env)
    env.client.post("/account/workspace/invite", data={"email": "a@b.co"})
    member = _team(env)[0]
    r = env.client.post("/account/workspace/remove", data={"member_id": member["id"]})
    assert "notice=" in r.headers["location"]
    assert "a@b.co" not in env.client.get("/account/workspace").text


def test_only_the_owner_can_invite_resend_or_remove(env):
    sent = _sent(env)
    env.client.post("/account/workspace/invite", data={"email": "a@b.co"})
    member = _team(env)[0]
    env.db.get_or_create_user("m1", "member@example.com", "client")
    member_user = {**dict(env.db.get_user("m1")), "client_scope_id": "u1"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: member_user)
    by_id = {"member_id": member["id"]}
    for path, data in (("invite", {"email": "x@y.co"}), ("resend", by_id), ("remove", by_id)):
        r = env.client.post(f"/account/workspace/{path}", data=data)
        assert "error=" in r.headers["location"] and "account+owner" in r.headers["location"], path
    assert len(_team(env)) == 1 and len(sent) == 1


def test_ten_invites_in_ten_minutes_is_the_limit(env):
    from webapp import rate_limit
    _sent(env)
    calls = []

    def limited(key, limit=0, window_s=0):
        if not key.startswith("invite:"):                      # other parts of the app use the limiter too
            return (True, 0)
        calls.append(key)
        return (len(calls) <= 10, 120)

    env.monkeypatch.setattr(rate_limit, "check", limited)
    results = [env.client.post("/account/workspace/invite", data={"email": f"p{i}@b.co"}).headers["location"]
               for i in range(11)]
    assert all("notice=" in r for r in results[:10]) and "Too+many" in results[10]
    assert calls[0] == "invite:u1"


def test_settings_uses_the_same_invite_function(env):
    sent = _sent(env)
    r = env.client.post("/settings/team/invite", data={"email": "dev@company.com"})
    assert r.status_code == 303 and "team_notice" in r.headers["location"]
    assert sent and _team(env)[0]["invited_email"] == "dev@company.com"
    bad = env.client.post("/settings/team/invite", data={"email": "dev@company.com"})
    assert "team_error" in bad.headers["location"]


def test_relative_times_read_like_people_say_them():
    from webapp.workspace import relative
    now = 1_000_000_000.0
    assert relative(now - 5, now) == "just now"
    assert relative(now - 120, now) == "2 minutes ago" and relative(now - 60, now) == "1 minute ago"
    assert relative(now - 3600, now) == "1 hour ago" and relative(now - 7300, now) == "2 hours ago"
    assert relative(now - 90000, now) == "yesterday" and relative(now - 3 * 86400, now) == "3 days ago"
    assert relative(now - 30 * 86400, now)[0].isalpha()                              # older than a week: a date


def test_recent_activity_is_newest_first_and_capped():
    from webapp import workspace
    now = time.time()
    orders = [{"id": f"o{i}", "original_filename": f"f{i}.mp3", "created_at": now - 1000 * i, "status": "delivered",
               "status_changed_at": now - 1000 * i + 10} for i in range(1, 5)]
    members = [{"status": "pending", "invited_at": now - 5, "invited_email": "a@b.co", "accepted_at": None,
                "member_name": None}]
    notes = [{"id": "n1", "title": "Ideas", "updated_at": now - 50}]
    feed = workspace.activity("u1", orders, members, notes, now)
    assert len(feed) == workspace.FEED
    assert feed[0]["title"] == "Invite sent" and feed[1]["title"] == "Note saved"
    stamps = [e["when"] for e in feed]
    assert stamps[0] == "just now"
    assert {e["kind"] for e in feed} <= {"upload", "done", "member", "invite", "note"}


def test_shared_files_notes_and_the_feed_show_real_data(env):
    from test_media_preview import _finished  # noqa: F401
    env.client.post("/account/notes/new")
    page = env.client.get("/account/workspace").text
    assert "Untitled note" in page and "Note saved" in page
    assert 'href="/account/notes"' in page


def test_integration_tiles_follow_what_is_switched_on(env):
    from webapp import workspace
    env.monkeypatch.setattr(env.app.meeting_bot, "configured", lambda: True)
    states = {t["name"]: t["live"] for t in workspace.tiles()}
    assert states["Zoom"] and states["Microsoft Teams"] and states["Google Meet"]
    env.monkeypatch.setattr(env.app.meeting_bot, "configured", lambda: False)
    assert not any(t["live"] for t in workspace.tiles() if t["name"] in ("Zoom", "Microsoft Teams", "Google Meet"))


def test_signed_out_visitors_are_sent_to_log_in(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    for method, path in (("get", "/account/workspace"), ("post", "/account/workspace/invite"),
                         ("post", "/account/workspace/resend"), ("post", "/account/workspace/remove")):
        extra = {} if method == "get" else {"data": {"email": "a@b.co", "member_id": "x"}}
        r = getattr(env.client, method)(path, **extra)
        assert r.status_code in (303, 307) and "/login" in r.headers["location"], path
