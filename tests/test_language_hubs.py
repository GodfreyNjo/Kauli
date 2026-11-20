"""The Swahili and Kikuyu pages: every page loads, is search-ready (one H1, a unique title and description, structured
data that matches what is on the page), states prices from the price card, and never promises what Kauli cannot do."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import billing, language_hub_content as content  # noqa: E402

PATHS = [f"/{lang}{tail}" for lang in content.ORDER for tail in ("", "/blog", *(f"/{s}" for s in content.SERVICES))]


def _get(env, path):
    r = env.client.get(path)
    assert r.status_code == 200, path
    return r.text


def _meta(html, name):
    m = re.search(rf'<meta name="{name}" content="([^"]*)"', html)
    return m.group(1) if m else ""


def _title(html):
    return re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip()


def _jsonld(html):
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


def test_every_page_loads_with_one_h1_and_a_unique_title_and_description(env):
    titles, descriptions = set(), set()
    for path in PATHS:
        html = _get(env, path)
        assert len(re.findall(r"<h1[ >]", html)) == 1, path
        title, desc = _title(html), _meta(html, "description")
        assert 20 <= len(title) <= 60, (path, title)
        assert 80 <= len(desc) <= 160, (path, len(desc))
        assert title not in titles and desc not in descriptions, path
        titles.add(title)
        descriptions.add(desc)


def test_pages_have_a_canonical_address_and_are_in_the_sitemap(env):
    sitemap = env.client.get("/sitemap.xml").text
    for path in PATHS:
        html = _get(env, path)
        assert re.search(rf'<link rel="canonical" href="[^"]*{re.escape(path)}"', html), path
        assert f"{path}</loc>" in sitemap, path


def test_structured_data_matches_the_visible_questions(env):
    for path in (f"/{lang}{tail}" for lang in content.ORDER for tail in ("", *(f"/{s}" for s in content.SERVICES))):
        html = _get(env, path)
        blocks = _jsonld(html)
        types = {b["@type"] for b in blocks}
        assert "FAQPage" in types and "BreadcrumbList" in types, path
        faq = next(b for b in blocks if b["@type"] == "FAQPage")
        assert len(faq["mainEntity"]) == html.count("<details>"), path
        for q in faq["mainEntity"]:
            assert q["name"].replace("&", "&amp;") in html or q["name"] in html, (path, q["name"])


def test_pages_serve_nairobi_but_never_mention_the_office(env):
    for path in PATHS:
        html = _get(env, path)
        html = html[html.index('class="lh-hero'):html.index("</section>", html.rindex('class="lh-cta"'))]
        for banned in ("Nairobi office", "Office in Nairobi", "Nation Centre", "Kimathi", "built in Nairobi"):
            assert banned not in html, (path, banned)
    html = _get(env, "/swahili")
    provider = next(b for b in _jsonld(html) if b["@type"] == "ProfessionalService")
    assert {"@type": "City", "name": "Nairobi"} in provider["areaServed"] and "address" not in provider


def test_prices_come_from_the_price_card(env):
    for market in ("intl", "ea"):
        card = billing.price_card_for(market)
        html = env.client.get(f"/swahili?market={market}").text
        assert f"${card['transcribe']['ai']:.2f}" in html and f"${card['transcribe']['human']:.2f}" in html
        assert f"${card['dub']['human']:.2f}" in html
    assert "{ai_tr}" not in html and "{hu_tr}" not in html


def test_kikuyu_pages_never_promise_ai_or_a_kikuyu_voice():
    for slug, spec in content.LANGUAGES["kikuyu"]["services"].items():
        text = json.dumps([spec["lede"], spec["sections"], spec["points"], spec["price_line"]]).lower()
        assert "instant ai" not in text and "instant" not in text, slug
        assert "into kikuyu" not in json.dumps(spec["lede"]).lower(), slug
    hub = content.LANGUAGES["kikuyu"]
    flat = json.dumps([hub["lede"], hub["trust"], hub["pills"]]).lower()
    assert "instant" not in flat and "seconds" not in flat
    dubbing = json.dumps(hub["services"]["dubbing"]["faq"]).lower()
    assert "no synthetic kikuyu voice" in dubbing


def test_no_provider_or_invented_figures_in_the_public_words():
    text = json.dumps(content.LANGUAGES, ensure_ascii=False).lower()
    for banned in ("azure", "groq", "assemblyai", "deepgram", "transkriptor", "contabo", "cloudflare", "lara",
                   "m-pesa", "mpesa", "certified"):
        assert banned not in text, banned
    for claim in re.findall(r"\d+(?:\.\d+)?%", text):
        assert claim in ("90%", "99%"), claim            # the two accuracy figures Kauli already publishes


def test_each_service_page_has_distinct_questions():
    seen = set()
    for lang in content.LANGUAGES.values():
        for spec in lang["services"].values():
            for q, _ in spec["faq"]:
                assert q not in seen or q.startswith(("How much", "Which subtitle", "Can you publish")), q
                seen.add(q)


def test_the_language_switcher_and_cross_links_exist(env):
    html = _get(env, "/kikuyu")
    assert 'href="/swahili"' in html and 'href="/human-review/kikuyu"' in html
    for s in content.SERVICES:
        assert f'href="/kikuyu/{s}"' in html
    assert 'href="/kikuyu/blog"' in html


def test_the_blog_page_lists_guides_about_the_language(env):
    for lang in content.ORDER:
        html = _get(env, f"/{lang}/blog")
        assert "BlogPosting" in html or "No guides" in html or "on their way" in html


def test_the_language_guides_follow_the_house_style_and_link_only_to_real_pages(env):
    from webapp import blog_guides, blog_language_guides as guide_mod, blog_seed
    guides = guide_mod.GUIDES
    assert len(guides) == 10 and len({g["slug"] for g in guides}) == 10
    known = {p["slug"] for p in blog_seed.POSTS} | {g["slug"] for g in blog_guides.GUIDES} | {g["slug"] for g in guides}
    pages = {f"/{lang}{tail}" for lang in content.ORDER for tail in ("", "/blog", *(f"/{s}" for s in content.SERVICES))}
    for g in guides:
        body = g["body_html"]
        takeaways = re.search(r'<div class="m-key-takeaways">(.*?)</div>', body, re.S)
        assert takeaways and takeaways.group(1).count("<li>") == 3, g["slug"]
        assert body.index("m-key-takeaways") < body.index("<h2>"), g["slug"]
        assert g["category"] in env.db.BLOG_CATEGORIES and 80 <= len(g["description"]) <= 300, g["slug"]
        for para in re.findall(r"<p>(.*?)</p>", body, re.S):
            assert para.count(". ") == 0 or "<a " in para, (g["slug"], para)         # one sentence a paragraph
        for href in re.findall(r'href="(/[^"#?]*)', body):
            if href.startswith("/blog/"):
                assert href[len("/blog/"):] in known, (g["slug"], href)
            else:
                extra = {"/human-review/kikuyu", "/human-review/swahili"}
                assert href in pages | extra, (g["slug"], href)
        assert not re.search(r"\b\d{2,3}% (faster|cheaper|more)", body), g["slug"]
        text = body.lower()
        for banned in ("azure", "groq", "assemblyai", "deepgram", "transkriptor", "contabo", "certified"):
            assert banned not in text, (g["slug"], banned)
        if g["slug"].startswith(("kikuyu", "how-to-write-g", "transcribing-kikuyu", "how-to-add-subtitles-to-a-k")):
            assert "instant ai" not in text.replace("no instant ai", ""), g["slug"]


def test_language_guides_are_seeded_once_and_listed_on_their_blog(env):
    from webapp import blog_guides, blog_language_guides as guide_mod
    env.db.get_or_create_user("s1", "staff@example.com", "staff")
    first = dict(blog_guides.seed_guides("s1", guides=guide_mod.GUIDES))
    assert set(first.values()) == {"published"} and len(first) == 10
    assert set(dict(blog_guides.seed_guides("s1", guides=guide_mod.GUIDES)).values()) == {"already seeded"}
    sw, ki = _get(env, "/swahili/blog"), _get(env, "/kikuyu/blog")
    assert "/blog/add-swahili-subtitles-to-youtube-videos" in sw and "BlogPosting" in sw
    assert "/blog/how-to-write-gikuyu-correctly-the-vowels-i-and-u" in ki
    assert "/blog/kikuyu-to-english-translation-proverbs-and-meaning" in _get(env, "/kikuyu/translation")
    assert "/blog/swahili-to-english-translation-for-video-and-audio" in _get(env, "/swahili/translation")
