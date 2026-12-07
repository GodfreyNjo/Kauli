"""FAQ structured data for blog posts, and the two guides written for creators and for US families."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import blog_faq, blog_guides  # noqa: E402

CREATORS = "add-captions-and-dub-videos-for-tiktok-reels-and-shorts"
US_FAMILIES = "translate-kikuyu-swahili-video-to-english-in-the-us"


def _guide(slug):
    return next(g for g in blog_guides.GUIDES if g["slug"] == slug)


def test_the_faq_section_becomes_question_and_answer_pairs():
    body = ("<p>Intro.</p><h2>Steps</h2><h3>Not a question</h3><p>Ignored.</p>"
            "<h2>Frequently asked questions</h2><h3>Is it free?</h3><p>Partly &amp; first.</p><p>Second.</p>"
            "<h3>Is it fast?</h3><p>Yes.</p><h2>Next steps</h2><h3>Nope</h3><p>Not part of it.</p>")
    assert blog_faq.faq_pairs(body) == [("Is it free?", "Partly & first. Second."), ("Is it fast?", "Yes.")]
    assert blog_faq.faq_pairs("<h2>Steps</h2><p>No FAQ here.</p>") == [] and blog_faq.faq_pairs("") == []


def test_a_post_with_an_faq_carries_faq_markup_that_repeats_the_page_and_is_marked_us_english(env):
    blog_guides.seed_guides(_staff(env))
    page = env.client.get(f"/blog/{CREATORS}").text
    blocks = re.findall(r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>', page, re.S)
    docs = [json.loads(b) for b in blocks]
    faq = next(d for d in docs if d["@type"] == "FAQPage")
    article = next(d for d in docs if d["@type"] == "Article")
    assert article["inLanguage"] == "en-US"
    names = [q["name"] for q in faq["mainEntity"]]
    assert "Does Kauli post to my accounts for me?" in names and len(names) == 4
    for q in faq["mainEntity"]:
        assert q["name"] in page and q["acceptedAnswer"]["text"].split(" ")[0] in page


def _staff(env):
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    return "s1"


def test_the_creators_guide_is_seo_ready_and_does_not_promise_posting_for_the_customer():
    g = _guide(CREATORS)
    assert len(g["title"]) <= 70 and 80 <= len(g["description"]) <= 160
    for word in ("TikTok", "Reels", "Shorts", "dub", "captions"):
        assert word.lower() in (g["title"] + g["description"] + g["body_html"]).lower(), word
    body = g["body_html"]
    assert "does not log in to your accounts or post for you" in body
    assert "post directly" not in body.lower() and "posts for you" not in body.lower()
    assert 'href="/solutions/video-dubbing"' in body and 'href="/solutions/captioning"' in body
    assert body.count("<h2>") >= 8 and "Frequently asked questions" in body


def test_the_us_guide_is_written_for_us_readers_and_says_what_kauli_does_not_do():
    g = _guide(US_FAMILIES)
    assert "US" in g["title"] and len(g["title"]) <= 70 and 80 <= len(g["description"]) <= 160
    body = g["body_html"]
    assert "United States" in body and "US dollars" in body and "/locations/dallas" in body
    assert "does not issue certified or sworn translations" in body
    assert "checked line by line by a Kikuyu speaker" in " ".join(body.split())
    assert "no automatic speech recognition" not in body
    assert g["category"] == "Localization"
    assert not re.search(r"\bcolour|\bfavourite|\bcentre\b", body)                              # US spelling throughout
