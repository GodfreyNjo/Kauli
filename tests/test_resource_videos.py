"""Kauli's own videos: customers watch them under Resources with no download button or link; the studios video is
for studio and company customers only; staff download every file from Staff > Resources."""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import resource_videos  # noqa: E402


def _files(env, tmp_path):
    folder = tmp_path / "resource_videos"
    folder.mkdir()
    for stem in ("kauli-getting-started", "kauli-for-studios", "kauli-dubbing-promo"):
        (folder / f"{stem}.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"\0" * 64)
        (folder / f"{stem}-thumbnail.jpg").write_bytes(b"\xff\xd8\xff")
    (folder / "kauli-dubbing-promo.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
    env.monkeypatch.setattr(resource_videos, "VIDEO_DIR", folder)


def _as(env, role):
    env.monkeypatch.setattr(env.app, "current_user",
                            lambda request: {**dict(env.db.get_user("u1")), "role": role, "client_scope_id": "u1"})


def test_customers_watch_the_walkthrough_without_a_download(env, tmp_path):
    _files(env, tmp_path)
    page = env.client.get("/account/resources").text
    assert 'src="/account/resources/video/getting-started.mp4"' in page and 'controlslist="nodownload' in page
    learn = page.split('id="rs-learn"')[1].split("</section>")[0]
    assert "/staff/resources/videos/" not in page and not re.search(r"\sdownload[\s>=]", learn)    # no download link
    assert "studios.mp4" not in page and "promo-dubbing" not in page          # not a studio, and promos are staff-only
    r = env.client.get("/account/resources/video/getting-started.mp4")
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    assert "attachment" not in r.headers.get("content-disposition", "")
    assert env.client.get("/account/resources/video/studios.mp4").status_code == 404
    assert env.client.get("/account/resources/video/promo-dubbing.mp4").status_code == 404
    assert env.client.get("/account/resources/video/..%2F..%2Fkauli.mp4").status_code == 404


def test_a_studio_with_a_quote_also_sees_the_studios_video(env, tmp_path):
    _files(env, tmp_path)
    from webapp import sales_db
    conn = sales_db._conn()
    conn.execute("INSERT INTO quotes (id, number, token, client_name, client_email, status, created_at) "
                 "VALUES ('q1', 'Q-1', 'tok', 'Ann', 'CLIENT@example.com', 'sent', ?)", (time.time(),))
    conn.commit()
    conn.close()
    page = env.client.get("/account/resources").text
    assert 'src="/account/resources/video/studios.mp4"' in page
    assert env.client.get("/account/resources/video/studios.mp4").status_code == 200


def test_staff_download_every_file_and_customers_cannot(env, tmp_path):
    _files(env, tmp_path)
    assert env.client.get("/staff/resources/videos/promo-dubbing.mp4", follow_redirects=False).status_code == 303
    _as(env, "staff")
    r = env.client.get("/staff/resources/videos/promo-dubbing.mp4")
    assert r.status_code == 200 and 'attachment; filename="kauli-dubbing-promo.mp4"' in r.headers["content-disposition"]
    assert env.client.get("/staff/resources/videos/promo-dubbing.srt").status_code == 200
    assert env.client.get("/staff/resources/videos/promo-dubbing.exe").status_code == 404
    page = env.client.get("/staff/resources").text
    assert 'href="/staff/resources/videos/getting-started.mp4" download' in page and "Studios and companies" in page
