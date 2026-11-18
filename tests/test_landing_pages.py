"""The two pages an ad lands on: the YouTube creators page and the podcast page."""
import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401

STATIC = Path(__file__).parent.parent / "webapp" / "static"


def _page(env, slug):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    r = env.client.get(f"/solutions/{slug}")
    assert r.status_code == 200, slug
    return r.text


def test_the_youtube_page_has_the_link_hero_short_cards_a_link_band_and_the_real_demo(env):
    html = _page(env, "youtubers")
    assert "sp-hero sp-h-art" in html and "art-link" in html and "Auto-fetches audio" in html
    assert 'id="sp-go"' in html and "Upload Now" in html and "Drag &amp; drop or click to upload" in html
    cards = ("Paste a link, not a file", "Push captions to your channel", "Auto-import your channel",
             "Up to 99% accurate")
    for card in cards:
        assert card in html, card
    assert "Just a YouTube URL." in html and "kb-cols-2" in html and 'class="kb-cta"' not in html
    assert 'id="sp-link-form"' in html and "Turn YouTube videos into captions." in html and "Get Audio" in html
    assert 'id="demo"' in html and "See it on a video like yours" in html and "hd-data" in html
    order = [html.index(mark) for mark in ('id="why-you"', 'id="get-link"', 'id="demo"')]
    assert order == sorted(order)                                   # cards, then the link band, then the demo
    assert "Talk to Us" not in html


def test_each_page_shows_only_its_own_demo_and_no_tab_bar(env):
    video = _page(env, "youtubers")
    pod = _page(env, "podcast-transcription")
    others = ("Meetings &amp; Calls", "Call Centers", "Interviews", "Courses", "News", "Field Work")
    for name, html, own, foreign in (("youtubers", video, "Creator Videos", "Podcasts"),
                                     ("podcast", pod, "Podcasts", "Creator Videos")):
        assert f"{own}</span>" in html, name
        assert f"{foreign}</span>" not in html, name
        for other in others:
            assert f"{other}</span>" not in html, (name, other)
        assert '<fieldset class="dm-fieldset" hidden>' in html, name          # one demo: no tabs to choose from
    assert '"scenario": "video"' in video.replace("&#34;", '"')
    assert "sp-demo-has-video" in pod and "sp-demo-has-video" not in video   # the podcast page has its own short video


def test_the_podcast_page_has_the_transcript_hero_five_short_cards_and_the_short_demo_video(env):
    html = _page(env, "podcast-transcription")
    assert "art-pod" in html and "[00:12]" in html and "Welcome to the show." in html and "sp-bar" in html
    for card in ("Speaker labels", "Timestamped lines", "Word, text and SRT", "Pricing for creators", "76+ languages"):
        assert card in html, card
    assert "kb-cols-4" in html and "Host and guest labels." in html
    assert "/static/demo/pods-demo.mp4" in html and "A podcast episode, start to finish" in html
    assert "hd-scenario" in html and (STATIC / "demo" / "pods-demo.mp4").exists()
    assert (STATIC / "demo" / "pods-demo.jpg").exists()


def test_the_upload_on_these_pages_goes_through_the_checks_first(env):
    html = _page(env, "youtubers")
    assert "/static/guest_try_client.js" in html and "checkFile" in html and "DOMContentLoaded" in html
    assert 'id="sp-ring"' in html and 'id="sp-cancel"' in html
    js = (STATIC / "guest_try_client.js").read_text(encoding="utf-8")
    for word in ("/try/precheck", "X-Try-Token", "/try/start", "/try/link", "/try/cancel"):
        assert word in js, word
    other = _page(env, "audio-to-text")
    assert "sp-hero sp-h-art" not in other and 'id="sp-link-form"' not in other     # other pages keep their own look


def test_a_guest_can_pass_the_checks_and_nothing_is_accepted_without_the_pass(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    wav = b"RIFF" + (36).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 24
    body = {"kind": "file", "name": "episode.wav", "size": 4096, "head": base64.b64encode(wav).decode(),
            "source_lang": "en", "service": "transcribe", "target_lang": ""}
    r = env.client.post("/try/precheck", json=body)
    assert r.status_code == 200 and r.json().get("token")
    refused = env.client.post("/try/start", data={"source_lang": "en", "service": "transcribe", "target_lang": ""},
                              files={"audio": ("episode.wav", b"x" * 4096, "audio/wav")})
    assert refused.status_code == 400 and "not checked" in refused.text
