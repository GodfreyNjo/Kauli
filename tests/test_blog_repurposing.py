"""The content-repurposing guide follows the house style, is built for search, and says only what the product does."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import blog_faq, blog_guides, blog_repurposing, blog_seed  # noqa: E402

GUIDE = blog_repurposing.GUIDES[0]


def test_the_guide_follows_the_house_style_and_links_only_to_real_pages(env):
    body = GUIDE["body_html"]
    takeaways = re.search(r'<div class="m-key-takeaways">(.*?)</div>', body, re.S)
    assert takeaways and takeaways.group(1).count("<li>") == 3
    assert body.index("m-key-takeaways") < body.index("<h2>")
    assert GUIDE["category"] in env.db.BLOG_CATEGORIES
    for para in re.findall(r"<p>(.*?)</p>", body, re.S):
        assert para.count(". ") == 0 or "<a " in para, para                      # one sentence a paragraph
    known = {p["slug"] for p in blog_seed.POSTS} | {g["slug"] for g in blog_guides.GUIDES}
    for href in re.findall(r'href="(/[^"#?]*)', body):
        if href.startswith("/blog/"):
            assert href[len("/blog/"):] in known, href
        elif href.startswith("/solutions/"):
            assert href[len("/solutions/"):] in env.app.SOLUTION_PAGES, href
        else:
            assert href in ("/swahili", "/kikuyu", "/demo", "/developers", "/languages", "/pricing"), href
    assert not re.search(r"\b\d{2,3}% (faster|cheaper|more)", body)
    for banned in ("azure", "groq", "assemblyai", "deepgram", "transkriptor", "contabo", "certified"):
        assert banned not in body.lower(), banned


def test_the_title_and_description_fit_a_search_result():
    assert 30 <= len(GUIDE["title"]) + len(" - Kauli") <= 60 and GUIDE["title"].startswith("Content Repurposing")
    assert 80 <= len(GUIDE["description"]) <= 160 and "content repurposing" in GUIDE["description"].lower()
    assert "content-repurposing" in GUIDE["slug"]


def test_the_questions_become_faq_data_that_matches_the_page(env):
    pairs = blog_faq.faq_pairs(GUIDE["body_html"])
    assert len(pairs) == len(blog_repurposing.FAQ) >= 5
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    assert dict(blog_guides.seed_guides("s1", guides=blog_repurposing.GUIDES))[GUIDE["slug"]] == "published"
    html = env.client.get(f"/blog/{GUIDE['slug']}").text
    blocks = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
    types = {b["@type"] for b in blocks}
    assert {"Article", "BreadcrumbList", "FAQPage"} <= types
    faq = next(b for b in blocks if b["@type"] == "FAQPage")
    assert len(faq["mainEntity"]) == len(pairs)
    assert html.count("<h1") == 1 and f'/blog/{GUIDE["slug"]}"' in html
    assert f"/blog/{GUIDE['slug']}</loc>" in env.client.get("/sitemap.xml").text


def test_the_guide_states_only_what_the_product_does():
    text = GUIDE["body_html"]
    for fact in ("Google Drive", "Google Docs", "Notion", "Slack", "Microsoft Teams", "webhooks",
                 "English and Swahili", "Chinese, German and Spanish", "SRT or VTT", "Do more with this file"):
        assert fact in text, fact
    for not_yet in ("Dropbox", "OneDrive"):
        assert not_yet not in text
