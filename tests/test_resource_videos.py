"""Kauli's own videos: customers watch them under Resources with no download button or link (or from YouTube once
uploaded); a new account is offered the walk-through once on Home; staff download every file from Staff > Resources."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import resource_videos  # noqa: E402


def _files(env, tmp_path):
    folder = tmp_path / "resource_videos"
    folder.mkdir()
    for stem in ("kauli-getting-started", "kauli-for-studios", "kauli-dubbing-promo", "kauli-translation-promo"):
        (folder / f"{stem}.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"\0" * 64)
        (folder / f"{stem}-thumbnail.jpg").write_bytes(b"\xff\xd8\xff")
    (folder / "kauli-dubbing-promo.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")
    env.monkeypatch.setattr(resource_videos, "VIDEO_DIR", folder)
    env.monkeypatch.setattr(resource_videos, "YOUTUBE", {})                   # each test says what is on YouTube


def _as(env, role):
    env.monkeypatch.setattr(env.app, "current_user",
                            lambda request: {**dict(env.db.get_user("u1")), "role": role, "client_scope_id": "u1"})


def test_customers_watch_the_walkthrough_without_a_download(env, tmp_path):
    _files(env, tmp_path)
    page = env.client.get("/account/resources").text
    assert 'src="/account/resources/video/getting-started.mp4"' in page and 'controlslist="nodownload' in page
    learn = page.split('id="rs-learn"')[1].split("</section>")[0]
    assert "/staff/resources/videos/" not in page and not re.search(r"\sdownload[\s>=]", learn)    # no download link
    assert 'src="/account/resources/video/studios.mp4"' not in page   # only the walk-through plays in the account
    assert "promo-translation" not in page and "promo-dubbing" not in page and "i6R3flz8V1I" not in page
    r = env.client.get("/account/resources/video/getting-started.mp4")
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    assert "attachment" not in r.headers.get("content-disposition", "")
    env.monkeypatch.setitem(resource_videos.VIDEOS, "secret", ("staff", "kauli-for-studios", "x", "y"))
    assert env.client.get("/account/resources/video/secret.mp4").status_code == 404     # staff-only stays hidden
    assert env.client.get("/account/resources/video/..%2F..%2Fkauli.mp4").status_code == 404


def test_once_on_youtube_the_video_plays_from_there(env, tmp_path):
    _files(env, tmp_path)
    env.monkeypatch.setitem(resource_videos.YOUTUBE, "getting-started", "abcDEF12345")
    env.monkeypatch.setitem(resource_videos.YOUTUBE, "studios", "IDW9TOdnkhk")
    page = env.client.get("/account/resources").text
    assert 'data-video-id="abcDEF12345"' in page and 'src="/account/resources/video/getting-started.mp4"' not in page
    assert 'href="https://youtu.be/IDW9TOdnkhk"' in page and 'data-video-id="IDW9TOdnkhk"' not in page  # a link
    home = env.client.get("/account/home").text
    assert 'href="https://youtu.be/IDW9TOdnkhk"' in home.split('id="welcome-dlg"')[1].split("</dialog>")[0]


def test_a_new_account_is_offered_the_tour_once_on_home(env, tmp_path):
    _files(env, tmp_path)
    home = env.client.get("/account/home").text
    assert 'id="welcome-dlg"' in home and "Welcome aboard" in home and "Maybe later" in home
    assert env.client.post("/account/tour/seen").json() == {"ok": True}
    assert 'id="welcome-dlg"' not in env.client.get("/account/home").text       # never again; it stays in Resources


def test_staff_download_every_file_and_customers_cannot(env, tmp_path):
    _files(env, tmp_path)
    assert env.client.get("/staff/resources/videos/promo-dubbing.mp4", follow_redirects=False).status_code == 303
    _as(env, "staff")
    r = env.client.get("/staff/resources/videos/promo-dubbing.mp4")
    assert r.status_code == 200 and 'attachment; filename="kauli-dubbing-promo.mp4"' in r.headers["content-disposition"]
    assert env.client.get("/staff/resources/videos/promo-dubbing.srt").status_code == 200
    assert env.client.get("/staff/resources/videos/promo-dubbing.exe").status_code == 404
    page = env.client.get("/staff/resources").text
    assert 'href="/staff/resources/media"' in page            # every file, with its tracks, is in the media library


def test_the_dubbing_promo_plays_on_the_dubbing_page_once_on_youtube(env):
    env.monkeypatch.setattr(resource_videos, "YOUTUBE", {})
    assert 'id="watch"' not in env.client.get("/dubbing").text
    env.monkeypatch.setitem(resource_videos.YOUTUBE, "promo-dubbing", "WhluyfO2DTA")
    page = env.client.get("/dubbing").text
    watch = page.split('id="watch"')[1].split("</section>")[0]
    assert 'data-video-id="WhluyfO2DTA"' in watch and 'src="/static/demo/promo-dubbing.jpg"' in watch
    assert "<iframe" not in watch                                   # YouTube is only contacted when play is pressed
    assert (Path(__file__).parent.parent / "webapp/static/demo/promo-dubbing.jpg").is_file()


def test_the_translation_promo_plays_on_the_home_page_once_on_youtube(env):
    env.monkeypatch.setattr(resource_videos, "YOUTUBE", {})
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)        # a signed-out visitor
    visitor = env.client
    assert 'id="watch"' not in visitor.get("/").text
    env.monkeypatch.setitem(resource_videos.YOUTUBE, "promo-translation", "p3Dn8uO-0-c")
    watch = visitor.get("/").text.split('id="watch"')[1].split("</section>")[0]
    assert 'data-video-id="p3Dn8uO-0-c"' in watch and 'src="/static/demo/promo-translation.jpg"' in watch
