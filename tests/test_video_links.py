"""A pasted link is fetched only when it is the address of a known video site: the downloader must never be
pointed at an address inside our own network, or at a page that merely mentions a video site."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import video_links  # noqa: E402

FETCHED = {
    "https://www.youtube.com/watch?v=abc123": "YouTube",
    "https://youtu.be/abc123": "YouTube",
    "https://m.youtube.com/watch?v=abc": "YouTube",
    "https://vimeo.com/123456": "Vimeo",
    "https://player.vimeo.com/video/123456": "Vimeo",
    "https://www.tiktok.com/@someone/video/7123": "TikTok",
    "https://vm.tiktok.com/ZMabc/": "TikTok",
    "https://www.twitch.tv/videos/123": "Twitch",
    "https://clips.twitch.tv/Abc": "Twitch",
    "https://www.dailymotion.com/video/x8abc": "Dailymotion",
    "https://dai.ly/x8abc": "Dailymotion",
    "https://soundcloud.com/artist/track": "SoundCloud",
    "https://www.loom.com/share/abcdef": "Loom",
    "https://rumble.com/v1abc-title.html": "Rumble",
    "HTTPS://WWW.VIMEO.COM/1": "Vimeo",
    "  https://vimeo.com/1  ": "Vimeo",
}
REFUSED = [
    "http://169.254.169.254/latest/meta-data/",              # the cloud's own address book
    "http://localhost:8000/admin",
    "http://127.0.0.1:4416/ping",
    "http://bgutil-provider:4416/",                           # a service on our own network
    "https://youtube.com.example.org/watch?v=1",              # a lookalike host
    "https://notvimeo.com/1",
    "https://example.org/?next=https://youtube.com/watch?v=1",
    "https://example.org/youtube.com/watch?v=1",
    "https://user@youtube.com@example.org/x",
    "https://youtube.com@example.org/x",
    "https://vimeo.com:8080/1",                               # an odd port
    "file:///etc/passwd",
    "ftp://vimeo.com/1",
    "javascript:alert(1)",
    "https://www.instagram.com/reel/abc/",                    # needs a sign-in: left out on purpose
    "https://www.facebook.com/watch/?v=1",
    "", "   ", "not a link", "https://",
]


@pytest.mark.parametrize("url,site", sorted(FETCHED.items()))
def test_a_link_on_a_known_video_site_is_recognised(url, site):
    assert video_links.site_for(url) == site


@pytest.mark.parametrize("url", REFUSED)
def test_any_other_address_is_refused(url):
    assert video_links.site_for(url) is None


def test_none_is_refused_too():
    assert video_links.site_for(None) is None


def test_the_downloader_is_never_started_for_a_refused_address(env, monkeypatch, tmp_path):
    started = []

    class Boom:
        def __init__(self, *args, **kwargs):
            started.append(args)
    monkeypatch.setattr(env.app.yt_dlp, "YoutubeDL", Boom)
    for url in ("http://169.254.169.254/latest/meta-data/", "https://example.org/youtube.com/watch?v=1"):
        with pytest.raises(ValueError):
            env.app._download_youtube(url, tmp_path)
    assert started == []


def test_the_refusal_names_the_sites_that_do_work(env):
    message = env.app.explain_youtube_failure(ValueError("unsupported url"))
    assert message == video_links.UNSUPPORTED
    for site in video_links.SITES:
        assert site in message


def test_only_a_youtube_link_gives_a_video_id_the_player_and_the_refetch_can_use(env, monkeypatch, tmp_path):
    class Fake:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=True):
            return {"id": "abc123", "title": "Talk"}

        def prepare_filename(self, info):
            path = tmp_path / "Talk.m4a"
            path.write_bytes(b"x")
            return str(path)
    monkeypatch.setattr(env.app.yt_dlp, "YoutubeDL", Fake)
    assert env.app._download_youtube("https://youtu.be/abc123", tmp_path)[2] == "abc123"
    assert env.app._download_youtube("https://vimeo.com/123456", tmp_path)[2] is None


def test_a_failed_fetch_from_another_site_is_explained_in_plain_words():
    private = video_links.explain(RuntimeError("This video is private"), "https://vimeo.com/1")
    assert "Vimeo" in private and "private" in private and "upload the file" in private
    gone = video_links.explain(RuntimeError("HTTP Error 404: Not Found"), "https://www.tiktok.com/@a/video/1")
    assert "TikTok" in gone and "unavailable" in gone
    other = video_links.explain(RuntimeError("???"), "https://rumble.com/v1.html")
    assert "Rumble" in other and "???" not in other
    blocked = RuntimeError("Sign in to confirm you're not a bot. Use --cookies")
    assert video_links.explain(blocked, "https://youtu.be/1") == video_links.explain_youtube(blocked)
    assert "blocking automatic downloads" in video_links.explain_youtube(blocked)


def test_the_order_form_says_which_sites_work(env):
    page = env.client.get("/account").text
    assert 'placeholder="Paste a video link"' in page and "Supported platforms: YouTube, Vimeo, TikTok" in page
    for site in video_links.SITES:
        assert site in page


# ---------------------------------------------------------------- when YouTube refuses our servers
RAW_BOT = "ERROR: [youtube] x: Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies"
WATCH = "https://www.youtube.com/watch?v=x5B_I8h-4Oc"


def _post_link(env, url=WATCH):
    form = {"source_lang": "en", "target_lang": "en", "service_level": "transcribe", "review_tier": "ai"}
    form["youtube_url"] = url
    return env.client.post("/account/orders", data=form)


def test_a_blocked_youtube_link_offers_to_record_it_from_the_persons_own_browser(env, monkeypatch):
    def blocked(url, dest):
        raise RuntimeError(RAW_BOT)
    monkeypatch.setattr(env.app, "_download_youtube", blocked)
    page = _post_link(env).text
    assert video_links.BLOCKED in page and 'id="ow-fallback"' in page and "data-full-load" in page
    assert "source=record&amp;system=1&amp;watch=" in page and "x5B_I8h-4Oc" in page
    assert env.db.list_orders_for_client("u1") == []                          # nothing was created or charged


def test_other_failures_do_not_offer_it(env, monkeypatch):
    def private(url, dest):
        raise RuntimeError("ERROR: Private video. Sign in if you've been granted access")
    monkeypatch.setattr(env.app, "_download_youtube", private)
    page = _post_link(env).text
    assert "private" in page.lower() and 'id="ow-fallback"' not in page


def test_the_record_screen_links_to_the_video_only_when_it_is_a_known_video_site(env):
    page = env.client.get("/account", params={"source": "record", "system": "1", "watch": WATCH}).text
    assert 'id="rec-watch"' in page and "Open the video in a new tab" in page
    assert 'href="https://www.youtube.com/watch?v=x5B_I8h-4Oc"' in page and 'rel="noopener noreferrer"' in page
    for bad in ("http://169.254.169.254/latest/meta-data/", "javascript:alert(1)", "https://example.org/youtube.com/x"):
        page = env.client.get("/account", params={"source": "record", "watch": bad}).text
        assert 'id="rec-watch"' not in page, bad


def test_the_recorder_starts_with_the_tabs_sound_when_it_is_sent_there():
    recorder = (Path(__file__).parent.parent / "webapp" / "static" / "recorder.js").read_text(encoding="utf-8")
    assert 'get("system") === "1"' in recorder and "useSystem = true; useMic = false" in recorder
    window_js = (Path(__file__).parent.parent / "webapp" / "static" / "order_window.js").read_text(encoding="utf-8")
    assert 'a.hasAttribute("data-full-load")' in window_js           # that link reloads the page: the recorder reads it


# ---------------------------------------------------------------- YouTube goes straight to the person's browser
def test_the_mode_is_browser_unless_the_server_can_fetch_youtube_itself(monkeypatch):
    for key in ("KAULI_YOUTUBE_FETCH", "KAULI_YOUTUBE_PROXY", "KAULI_YOUTUBE_COOKIES_FILE"):
        monkeypatch.delenv(key, raising=False)
    assert video_links.youtube_mode() == "browser"
    monkeypatch.setenv("KAULI_YOUTUBE_PROXY", "http://user:pw@proxy.example:8080")
    assert video_links.youtube_mode() == "server"                          # a residential proxy: the server can do it
    monkeypatch.delenv("KAULI_YOUTUBE_PROXY")
    monkeypatch.setenv("KAULI_YOUTUBE_COOKIES_FILE", "/data/cookies.txt")
    assert video_links.youtube_mode() == "server"
    monkeypatch.setenv("KAULI_YOUTUBE_FETCH", "browser")
    assert video_links.youtube_mode() == "browser"                         # an explicit choice wins


def test_only_youtube_links_are_sent_to_the_browser(monkeypatch):
    monkeypatch.setenv("KAULI_YOUTUBE_FETCH", "browser")
    assert video_links.needs_browser(WATCH) and video_links.needs_browser("https://youtu.be/abc")
    assert not video_links.needs_browser("https://vimeo.com/123") and not video_links.needs_browser("https://example.org/")
    monkeypatch.setenv("KAULI_YOUTUBE_FETCH", "server")
    assert not video_links.needs_browser(WATCH)


def test_a_pasted_youtube_link_is_not_fetched_by_the_server_when_the_browser_is_to_capture_it(env, monkeypatch):
    monkeypatch.setenv("KAULI_YOUTUBE_FETCH", "browser")
    calls = []
    monkeypatch.setattr(env.app, "_download_youtube", lambda url, dest: calls.append(url))
    page = _post_link(env).text
    assert calls == [] and video_links.BROWSER_ONLY in page and 'id="ow-fallback"' in page
    assert env.db.list_orders_for_client("u1") == []
    vimeo = _post_link(env, "https://vimeo.com/123456")                      # other sites are still fetched
    assert calls == ["https://vimeo.com/123456"] or vimeo.status_code in (200, 303)


def test_the_form_tells_the_wizard_where_youtube_is_captured(env, monkeypatch):
    monkeypatch.setenv("KAULI_YOUTUBE_FETCH", "browser")
    page = env.client.get("/account").text
    assert 'data-yt-mode="browser"' in page and 'id="yt-browser-note"' in page
    monkeypatch.setenv("KAULI_YOUTUBE_FETCH", "server")
    page = env.client.get("/account").text
    assert 'data-yt-mode="server"' in page and 'id="yt-browser-note"' not in page
    wizard = (Path(__file__).parent.parent / "webapp" / "static" / "client_wizard.js").read_text(encoding="utf-8")
    assert 'card.dataset.ytMode === "browser"' in wizard and "source=record&system=1&watch=" in wizard
    assert "YOUTUBE_LINK.test(url)" in wizard
