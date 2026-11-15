"""The page for customers in the United States, and the two guides written for US readers."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import blog_guides, seo_pages, us_market  # noqa: E402

ADA = "video-captioning-for-ada-and-wcag-guide-for-us-teams"
SPANISH = "spanish-transcription-and-captions-for-us-audiences"


@pytest.fixture
def visitor(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    return env


def _guide(slug):
    return next(g for g in blog_guides.GUIDES if g["slug"] == slug)


def _blocks(page):
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]


def test_the_us_page_speaks_to_us_customers_in_dollars_with_the_dallas_office(visitor):
    page = visitor.client.get("/us").text
    assert "Transcription, Captions and Translation in the United States" in page
    assert "US dollars" in page and "3710 Rawlins St, Suite 1420, Dallas, TX 75219, USA" in page
    assert 'content="en_US"' in page and 'href="/locations/dallas"' in page
    description = re.search(r'<meta name="description" content="(.*?)"', page).group(1)
    assert 60 <= len(description) <= 160


def test_the_us_page_has_service_faq_and_breadcrumb_data_that_matches_the_page(visitor):
    page = visitor.client.get("/us").text
    docs = _blocks(page)
    service = next(d for d in docs if d["@type"] == "Service")
    assert service["areaServed"]["name"] == "United States" and service["offers"]["priceCurrency"] == "USD"
    assert service["inLanguage"] == "en-US"
    faq = next(d for d in docs if d["@type"] == "FAQPage")
    assert len(faq["mainEntity"]) == len(us_market.FAQ)
    for q, _a in us_market.FAQ:
        assert q in page
    assert any(d["@type"] == "BreadcrumbList" for d in docs)


def test_every_link_on_the_us_page_goes_somewhere_real(visitor):
    blog_guides.seed_guides(_staff(visitor))                      # the creators guide is published at startup
    page = visitor.client.get("/us").text
    hrefs = set(re.findall(r'href="(/[^"#?]*)', page))
    for href in sorted(hrefs):
        if href.startswith(("/static", "/login", "/lang/")) or href in ("/", "/us"):
            continue
        assert visitor.client.get(href).status_code in (200, 307), href


def test_the_languages_listed_are_the_ones_with_us_communities_and_include_spanish(visitor):
    labels = [r["label"] for r in us_market.community_languages()]
    assert "Spanish" in labels and "Somali" in labels and "Vietnamese" in labels and len(labels) > 20
    assert 'href="/transcribe/spanish"' in visitor.client.get("/us").text


def test_it_is_in_the_sitemap_and_the_footer(visitor):
    assert "/us</loc>" in visitor.client.get("/sitemap.xml").text
    assert 'href="/us">For the United States</a>' in visitor.client.get("/").text


def test_the_compliance_wording_is_careful_and_certified_translation_is_ruled_out():
    page_text = " ".join(a for _q, a in us_market.FAQ)
    assert "not legal advice" in page_text and "does not certify compliance" in page_text
    assert "does not issue certified or sworn translations" in page_text
    claims = r"\b(is|are) ADA compliant\b|guarantee"
    assert not re.search(claims, page_text, re.I)


def test_the_ada_guide_hedges_the_rules_and_does_not_promise_compliance():
    g = _guide(ADA)
    body = g["body_html"]
    assert "not legal advice" in (g["description"] + body)
    assert "No, Kauli gives you captions and transcripts" in body
    assert "ask your counsel or compliance team" in body and "check the current dates" in body
    assert "1.2.2" in body and "1.2.4" in body and "Level AA" in body
    assert not re.search(r"\bguarantee|100% (compliant|accurate)|fully compliant", body, re.I)
    assert len(g["title"]) <= 70 and 80 <= len(g["description"]) <= 160
    assert g["category"] == "Accessibility & Compliance"


def test_the_spanish_guide_is_us_english_and_does_not_promise_human_review():
    g = _guide(SPANISH)
    body = g["body_html"]
    assert "Spanglish" in body and "does not issue certified or sworn translations" in body
    assert "the Spanish human review page shows whether human review is available" in body
    assert not re.search(r"\bcolour|\bfavourite|\bcentre\b", body)
    assert seo_pages.known("spanish") and len(g["title"]) <= 70 and 80 <= len(g["description"]) <= 160


def test_both_guides_publish_with_faq_markup(visitor):
    blog_guides.seed_guides(_staff(visitor))
    for slug in (ADA, SPANISH):
        page = visitor.client.get(f"/blog/{slug}").text
        faq = next(d for d in _blocks(page) if d["@type"] == "FAQPage")
        assert len(faq["mainEntity"]) == 4, slug


def _staff(env):
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    return "s1"
