"""Fixes from the December 2026 site audit: light blog pictures, transcripts on public pages, cookie choices."""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import podcast, transcripts  # noqa: E402

TEMPLATES = Path(__file__).parent.parent / "webapp" / "templates"


def _jsonld(page: str) -> list:
    out = []
    for block in re.findall(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', page, re.S):
        data = json.loads(block)
        out += data if isinstance(data, list) else [data]
    return out


def _cover_post(env, tmp_path):
    from PIL import Image
    big = tmp_path / "cover.png"
    Image.new("RGB", (2400, 1260), (8, 120, 200)).save(big)
    post_id = env.db.create_blog_post(slug="cover-test", title="Cover test", description="d" * 90, body_html="<p>x</p>",
                                      author_id="u1", status="published", category="Localization")
    env.db.set_blog_post_cover_image(post_id, str(big))
    return post_id, big


def test_a_cover_is_sent_at_the_width_the_page_shows_it(env, tmp_path):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    post_id, big = _cover_post(env, tmp_path)
    small = env.client.get(f"/blog-cover/{post_id}?w=640")
    assert small.status_code == 200 and small.headers["content-type"] == "image/webp"
    assert len(small.content) < big.stat().st_size / 5 and "max-age" in small.headers["cache-control"]
    assert env.client.get(f"/blog-cover/{post_id}?w=1200&f=jpg").headers["content-type"] == "image/jpeg"
    assert env.client.get(f"/blog-cover/{post_id}?w=7").headers["content-type"] == "image/png"   # known widths only
    page = env.client.get("/blog").text
    assert f'src="/blog-cover/{post_id}?w=640"' in page and "background-image:url('/blog-cover" not in page
    post = env.client.get("/blog/cover-test").text
    assert 'width="1200" height="630"' in post and f"/blog-cover/{post_id}?w=1200&amp;f=jpg" in post


def test_kauli_transcript_lines_keep_their_times_and_speakers():
    text = "[00:00:05] Speaker 1: Hello there.\n\n[01:02:03] Amina: Karibu.\nNo stamp here"
    lines = transcripts.lines_from_text(text)
    assert [(x["t"], x["who"], x["text"]) for x in lines] == [
        (5, "Speaker 1", "Hello there."), (3723, "Amina", "Karibu."), (None, "", "No stamp here")]
    assert transcripts.plain(lines).startswith("Speaker 1: Hello there. Amina: Karibu.")


def _episode(env, text):
    conn = env.db.get_conn()
    conn.execute("INSERT INTO podcast_shows (id, title, kind, url, spotify_id, created_at) "
                 "VALUES ('sh1', 'Kauli Guides', 'feed', 'https://example.com/feed.xml', '', ?)", (time.time(),))
    conn.execute("INSERT INTO podcast_episodes (id, show_id, guid, title, description, published_at, audio_url, "
                 "page_url, duration_s, created_at, transcript_text) VALUES ('ep1', 'sh1', 'g1', 'Check your numbers', "
                 "'A guide.', ?, 'https://cdn.example.com/ep1.mp3', '', 600, ?, ?)", (time.time(), time.time(), text))
    conn.commit()
    conn.close()


def test_an_episode_transcript_is_collapsible_searchable_and_follows_the_audio(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    podcast.list_shows()                                           # makes the tables when they are not there yet
    _episode(env, "\n".join(f"[00:0{i}:00] Host: Line number {i}." for i in range(6)))
    page = env.client.get("/podcast/ep1").text
    assert '<details class="tx-box">' in page and 'data-media="pod-audio"' in page and 'id="pod-audio"' in page
    assert 'class="tx-search"' in page and 'aria-label="Play from 00:03:00"' in page
    assert "/static/transcript.js" in page
    episode = next(d for d in _jsonld(page) if d["@type"] == "PodcastEpisode")
    assert episode["transcript"].startswith("Host: Line number 0.") and episode["timeRequired"] == "PT10M"


def test_the_dubbing_videos_carry_their_words_for_readers_and_search_engines(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    page = env.client.get("/dubbing").text
    videos = [d for d in _jsonld(page) if d["@type"] == "VideoObject"]
    assert {v["inLanguage"] for v in videos} == {"en", "es"}
    assert all(v["transcript"] and v["uploadDate"] for v in videos)
    assert '<li lang="es">' in page and "What they say" in page
    home = env.client.get("/").text
    assert any(d["@type"] == "VideoObject" for d in _jsonld(home))


def test_refusing_cookies_is_one_click_and_analytics_never_shares_for_advertising():
    base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    notice = base.split('id="cookie-notice"')[1].split("</div>\n  </div>")[0]
    assert 'id="cookie-notice-decline"' in notice and "Necessary only" in notice and "Accept all" in notice
    assert "navigator.globalPrivacyControl === true" in base
    ga = (TEMPLATES / "_ga.html").read_text(encoding="utf-8")
    assert "allow_google_signals: false" in ga and "allow_ad_personalization_signals: false" in ga


def test_the_demo_language_chips_are_drawn_before_the_script_runs(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    page = env.client.get("/try").text
    chip = page.split('id="dm-to">')[1].split("</span></span>")[0]
    assert re.search(r"<span>\w+", chip) and 'id="dm-from"><i class="lang-flag flag-en"' in page


def test_video_upload_dates_carry_a_time_and_a_timezone(env):
    from datetime import datetime
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    for path in ("/", "/dubbing"):
        for video in (d for d in _jsonld(env.client.get(path).text) if d["@type"] == "VideoObject"):
            stamp = datetime.fromisoformat(video["uploadDate"])                # Google: a full datetime with a timezone
            assert "T" in video["uploadDate"] and stamp.tzinfo is not None, video["uploadDate"]
