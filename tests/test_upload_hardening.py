"""Upload hardening: file names with tricks in them, media tools that may only read the local file, storage links signed
for one size and one account, link fetches that never reach our own network, and the content report form."""
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import r2_uploads, upload_security as us, video_links  # noqa: E402

MEDIA = us.ALLOWED_MEDIA_EXTENSIONS


@pytest.mark.parametrize("name", ["song.mp3%00.php", "evil.php", "song.mp3\x00.exe", "evil\u202e3pm.exe",
                                  "a\nb.mp3", "track.mp3.exe", ""])
def test_names_with_tricks_are_refused(name):
    with pytest.raises(us.UploadRejected):
        us.clean_name(name, MEDIA)


@pytest.mark.parametrize("name,ext", [("Episode 4.MP3", ".mp3"), ("../../etc/talk.wav", ".wav"), ("clip.mp4. ", ".mp4"),
                                      ("C:\\Users\\me\\voice.m4a", ".m4a"), ("Mahojiano%20ya%20leo.mp3", ".mp3")])
def test_ordinary_names_are_accepted_and_stored_under_a_random_name(name, ext):
    assert us.clean_name(name, MEDIA) == ext
    stored, got = us.safe_stored_filename(name, MEDIA)
    assert got == ext and stored.endswith(ext) and len(stored) == 32 + len(ext) and "/" not in stored


def test_ffprobe_and_ffmpeg_may_only_read_the_local_file(monkeypatch, tmp_path):
    seen = []

    def run(cmd, **kw):
        seen.append((cmd, kw))
        raise OSError("not really running")
    monkeypatch.setattr(us.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(us.subprocess, "run", run)
    us.probe_media(str(tmp_path / "a.mp4"))
    us.sanitize_media_copy(str(tmp_path / "a.mp4"), str(tmp_path / "b.mp4"))
    assert len(seen) == 2
    for cmd, kw in seen:
        i = cmd.index("-protocol_whitelist")
        assert cmd[i + 1] == "file,pipe" and i < cmd.index(next(c for c in cmd if c.endswith("a.mp4")))
        if sys.platform != "win32":
            assert kw.get("preexec_fn") is not None                         # memory and CPU ceilings on the server


def test_storage_keys_are_random_and_only_upload_keys_are_ever_touched():
    key = r2_uploads.new_upload_key("../My <secret> podcast.MP3", "owner-1")
    assert key.startswith("client-uploads/") and key.endswith(".mp3") and "secret" not in key and ".." not in key
    assert r2_uploads.is_upload_key(key)
    for bad in ("backups/kauli_demo.db.gz", "client-uploads/../backups/x", "uploads/abc.mp3", "client-uploads/zz.mp3"):
        assert not r2_uploads.is_upload_key(bad), bad
    assert r2_uploads.belongs_to(key, "owner-1") and not r2_uploads.belongs_to(key, "someone-else")
    assert r2_uploads.name_for(key) == "My <secret> podcast.MP3"            # kept for display only, then forgotten
    assert r2_uploads.name_for(key) == "Recording.mp3"


def test_the_storage_link_is_signed_for_the_size_and_refuses_without_one(env, monkeypatch):
    signed = {}
    monkeypatch.setattr(r2_uploads, "r2_configured", lambda: True)
    monkeypatch.setattr(r2_uploads, "generate_presigned_put",
                        lambda key, ctype, size: signed.update(key=key, size=size) or "https://put.example/x")
    form = {"filename": "talk.mp3", "content_type": "audio/mpeg"}
    assert env.client.post("/account/orders/presign-upload", data=form).status_code == 409
    too_big = env.client.post("/account/orders/presign-upload", data={**form, "size": str(us.MAX_UPLOAD_BYTES + 1)})
    assert too_big.status_code == 400
    assert env.client.post("/account/orders/presign-upload", data={**form, "filename": "x.mp3%00.php",
                                                                     "size": "100"}).status_code == 400
    r = env.client.post("/account/orders/presign-upload", data={**form, "size": "12345"})
    assert r.status_code == 200 and signed["size"] == 12345 and r.json()["upload_key"] == signed["key"]


def test_a_link_whose_host_points_inside_our_network_is_not_fetched(monkeypatch):
    def fake(addresses):
        return lambda host, port: [(socket.AF_INET, 0, 0, "", (a, 0)) for a in addresses]
    url = "https://www.youtube.com/watch?v=abc"
    for inside in (["127.0.0.1"], ["10.0.0.5"], ["169.254.169.254"], ["142.250.1.1", "192.168.1.2"]):
        monkeypatch.setattr(video_links.socket, "getaddrinfo", fake(inside))
        assert not video_links.public_host(url), inside
    monkeypatch.setattr(video_links.socket, "getaddrinfo", fake(["142.250.1.1"]))
    assert video_links.public_host(url)


def test_someone_can_report_content_and_staff_see_it(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    sent = []
    mailer = env.app.content_reports.mailer
    env.monkeypatch.setattr(mailer, "send_email", lambda *a, **k: sent.append(a) or (True, "id"))
    page = env.client.get("/report?url=https://kauli-forgemedia.com/s/abc")
    assert page.status_code == 200 and "Report content" in page.text and "/s/abc" in page.text
    bad = env.client.post("/report", data={"url": "x", "reason": "nope", "details": "short", "email": "a@b.c"})
    assert bad.status_code == 400
    form = {"url": "https://kauli-forgemedia.com/s/abc", "reason": "copyright",
            "details": "This is my song, used without permission.", "email": "me@x.org"}
    good = env.client.post("/report", data=form)
    assert good.status_code == 200 and "We have your report" in good.text and len(sent) == 1
    conn = env.db.get_conn()
    row = conn.execute("SELECT * FROM content_reports").fetchone()
    conn.close()
    assert row["reason"] == "copyright" and row["status"] == "open"
    staff = {**dict(env.db.get_user("u1")), "role": "staff", "email": "ops@kauli.test", "is_admin": 0}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: staff)
    listing = env.client.get("/staff/reports")
    assert listing.status_code == 200 and row["id"] in listing.text
    env.client.post(f"/staff/reports/{row['id']}/status", data={"status": "removed", "note": "Share link turned off"})
    conn = env.db.get_conn()
    after = conn.execute("SELECT status, action_note, handled_by FROM content_reports").fetchone()
    conn.close()
    assert tuple(after) == ("removed", "Share link turned off", "ops@kauli.test")


def test_a_bot_filling_the_hidden_field_is_thanked_but_nothing_is_saved(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    r = env.client.post("/report", data={"url": "u", "reason": "other", "details": "spam spam spam", "email": "a@b.c",
                                         "website": "http://spam"})
    env.app.content_reports.ensure_table()
    conn = env.db.get_conn()
    count = conn.execute("SELECT COUNT(*) FROM content_reports").fetchone()[0]
    conn.close()
    assert r.status_code == 200 and count == 0
