"""Phase 1 of the UX plan.

The free upload is the first thing every "free" button opens, a real /pricing page with a short version on the home
page, a shorter hero, phone audio formats (WhatsApp voice notes, AMR, 3GP) accepted everywhere, and MP3s without an
ID3 tag recognised.
"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import upload_security  # noqa: E402

TEMPLATES = Path(__file__).parent.parent / "webapp" / "templates"
PHONE_FORMATS = (".opus", ".ogg", ".oga", ".aac", ".amr", ".3gp", ".webm")


@pytest.fixture
def visitor(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    return env


def _hero(page):
    return page.split('class="tk-hero"')[1].split('class="hx-strip"')[0]


def test_every_free_button_on_the_home_page_opens_the_upload_not_a_sign_up_form(visitor):
    page = visitor.client.get("/").text
    for where in ("announce", "hero", "pricing-ai", "final", "exit"):
        tag = re.search(r'<a [^>]*data-cta="%s"[^>]*>' % where, page).group(0)
        assert "data-upload-cta" in tag and "/login" not in tag, where
    assert '<a href="/#try-card" class="btn cta-olive" data-cta="nav" data-upload-cta>Upload free</a>' in page
    assert "file.click();" in page and 'kauliTrack("upload_picker_opened"' in page
    assert 'href="/login" class="m-nav-signin">Sign in</a>' in page          # returning customers sign in in one tap


def test_the_hero_is_short_with_the_button_straight_under_the_headline(visitor):
    hero = _hero(visitor.client.get("/").text)
    assert "tk-more" not in hero and "Learn more" not in hero
    assert hero.index("tk-hero-sub") < hero.index("tk-hero-ctas")
    assert "Upload a file, free" in hero and "No account needed for your first file" in hero
    assert 'class="tk-band"' not in visitor.client.get("/").text            # the band repeated the hero


def test_the_upload_box_says_what_happens_next_and_counts_each_step(visitor):
    page = visitor.client.get("/").text
    assert "Try Kauli free" in page and "Try it now" not in page and "Free for 30 minutes" in page
    script = (Path(__file__).parent.parent / "webapp" / "static" / "home_try.js").read_text(encoding="utf-8")
    assert '/static/home_try.js' in page
    for event in ("upload_start", "upload_complete", "upload_error"):
        assert f'track("{event}"' in script


def test_pricing_has_its_own_page_and_the_home_page_shows_the_short_version(visitor):
    home = visitor.client.get("/").text
    assert 'id="pricing"' in home and 'id="pz"' not in home and 'href="/pricing"' in home
    resp = visitor.client.get("/pricing")
    assert resp.status_code == 200
    page = resp.text
    assert 'id="pz"' in page and 'id="pz-plans"' in page and "<h1" in page and 'rel="canonical"' in page
    docs = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    faq = next(d for d in docs if d["@type"] == "FAQPage")
    assert len(faq["mainEntity"]) == 7                                   # six questions and how much dubbing costs
    assert "/pricing</loc>" in visitor.client.get("/sitemap.xml").text


def test_phone_audio_formats_are_accepted_by_every_upload_picker_and_the_server():
    for name in ("marketing.html", "solution_page.html", "client_dashboard.html", "order_detail.html"):
        text = (TEMPLATES / name).read_text(encoding="utf-8")
        pickers = re.findall(r'<input type="file"[^>]*name="audio"[^>]*>'
                             r'|<input type="file" id="(?:try|sp)-file"[^>]*>', text)
        assert pickers, name
        for tag in pickers:
            for ext in PHONE_FORMATS:
                assert ext in tag, (name, ext)
    for ext in PHONE_FORMATS:
        assert ext in upload_security.ALLOWED_MEDIA_EXTENSIONS, ext


@pytest.mark.parametrize("head, kind", [
    (b"\xff\xfa\x90\x00", "mpeg-audio"),     # MP3 with CRC, no ID3 tag
    (b"\xff\xe3\x18\xc4", "mpeg-audio"),     # MPEG-2.5 layer III, common on phones
    (b"\xff\xf0\x50\x80", "mpeg-audio"),     # ADTS AAC
    (b"#!AMR\n\x3c", "amr"),
    (b"\x00\x00\x00\x18ftyp3gp4", "iso-bmff"),
    (b"OggS\x00\x02", "ogg"),
])
def test_phone_recordings_are_recognised_by_their_first_bytes(head, kind):
    assert upload_security.sniff_container(head) == kind


def test_text_and_images_are_still_turned_away():
    for head in (b"%PDF-1.7", b"\x89PNG\r\n", b"PK\x03\x04", b"hello world"):
        assert upload_security.sniff_container(head) is None
