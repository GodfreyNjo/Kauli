"""The Swahili and Kikuyu pages: a hub for each language, four service pages under each, and a blog for each.

/swahili and /kikuyu answer "Swahili transcription, translation, dubbing and subtitles" in one place and link to
/swahili/transcription, /swahili/translation, /swahili/dubbing and /swahili/subtitles (the same for Kikuyu).
/swahili/blog and /kikuyu/blog list the guides about that language. The words are in language_hub_content.py, the
prices come from the price card (so a page can never disagree with the order form) and the structured data repeats
exactly what the visitor can read.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from . import billing, db, language_hub_content as content

router = APIRouter()
A = None

SERVICE_TAGS = {"transcription": ("transcrib",), "translation": ("translat",), "dubbing": ("dubb", "voice-over"),
                "subtitles": ("subtitle", "caption")}
SERVICE_SUMMARY = {
    "transcription": "Audio and video turned into accurate text, with speaker labels and timestamps.",
    "translation": "Recordings and transcripts translated so they read naturally to your audience.",
    "dubbing": "Your video voiced in another language from a checked script.",
    "subtitles": "SRT and VTT files, or captions published straight to YouTube.",
}


def register(app_module) -> None:
    global A
    A = app_module
    for slug in content.ORDER:
        router.add_api_route(f"/{slug}", _hub_handler(slug), methods=["GET"], response_class=HTMLResponse)
        router.add_api_route(f"/{slug}/blog", _blog_handler(slug), methods=["GET"], response_class=HTMLResponse)
        for service in content.SERVICES:
            router.add_api_route(f"/{slug}/{service}", _service_handler(slug, service), methods=["GET"],
                                 response_class=HTMLResponse)
    app_module.app.include_router(router)


def sitemap_entries(base: str) -> list[tuple[str, str]]:
    out = []
    for slug in content.ORDER:
        out += [(f"{base}/{slug}", "0.9"), (f"{base}/{slug}/blog", "0.7")]
        out += [(f"{base}/{slug}/{s}", "0.8") for s in content.SERVICES]
    return out


def llms_lines(base: str) -> str:
    """The languages page and the Swahili and Kikuyu pages, as lines of llms.txt."""
    lines = [f"- [All languages]({base}/languages)"]
    for slug in content.ORDER:
        lang = content.LANGUAGES[slug]
        lines.append(f"- [{lang['title']}]({base}/{slug}) / [{lang['name']} guides]({base}/{slug}/blog)")
    return "\n".join(lines)


def _prices(request: Request) -> dict[str, str]:
    card = billing.price_card_for(A._display_market(request))
    return {"ai_tr": f"{card['transcribe']['ai']:.2f}", "ai_tl": f"{card['translate']['ai']:.2f}",
            "ai_dub": f"{card['dub']['ai']:.2f}", "hu_tr": f"{card['transcribe']['human']:.2f}",
            "hu_tl": f"{card['translate']['human']:.2f}", "hu_dub": f"{card['dub']['human']:.2f}"}


def _fill(text: str, prices: dict[str, str]) -> str:
    return text.format(**prices)


def _faq(pairs, prices) -> list[tuple[str, str]]:
    return [(q, _fill(a, prices)) for q, a in pairs]


def _posts(keywords, limit: int | None = None) -> list[dict]:
    """Published guides that are about this language, newest first, matched on title, address and summary."""
    out = []
    for p in db.list_blog_posts(published_only=True):
        text = f"{p['title']} {p['slug']} {p['description'] or ''}".lower()
        if any(k in text for k in keywords):
            tags = [s for s, keys in SERVICE_TAGS.items() if any(k in text for k in keys)]
            out.append({**dict(p), "services": tags})
    out.sort(key=lambda p: -(p["published_at"] or 0))
    return out[:limit] if limit else out


def _provider(base: str) -> dict:
    return {"@type": "ProfessionalService", "name": "Kauli", "url": f"{base}/",
            "areaServed": [{"@type": "City", "name": "Nairobi"}, {"@type": "Country", "name": "Kenya"},
                           {"@type": "Place", "name": "Worldwide"}]}


def _offer(lang: dict, slug: str, service: str, base: str) -> dict:
    name = f"{lang['name']} {content.SERVICE_LABELS[service].lower()}"
    return {"@type": "Offer", "itemOffered": {"@type": "Service", "name": name, "url": f"{base}/{slug}/{service}"}}


def _posting(post: dict, base: str) -> dict:
    return {"@type": "BlogPosting", "headline": post["title"], "url": f"{base}/blog/{post['slug']}"}


def _context(request: Request, lang: dict, path: str, title: str, description: str) -> dict:
    prices = _prices(request)
    ctx = A._marketing_context(home="/", market=A._display_market(request))
    ctx.update({"lang": lang, "slug": lang["name"].lower(), "prices": prices, "page_title": title,
                "page_description": description, "page_path": path,
                "other": content.LANGUAGES[lang["other"]], "service_labels": content.SERVICE_LABELS,
                "services": content.SERVICES, "base_url": A._site_base(request)})
    return ctx


def _hub_handler(slug: str):
    def hub(request: Request):
        lang = content.LANGUAGES[slug]
        ctx = _context(request, lang, f"/{slug}", lang["title"], lang["description"])
        base, prices = ctx["base_url"], ctx["prices"]
        faq = _faq(lang["faq"], prices)
        cards = [{"slug": s, "label": content.SERVICE_LABELS[s], "href": f"/{slug}/{s}", "summary": SERVICE_SUMMARY[s],
                  "price": _fill(lang["services"][s]["price_line"], prices)} for s in content.SERVICES]
        ctx.update({"faq": faq, "cards": cards, "posts": _posts(lang["keywords"], 3), "blog_href": f"/{slug}/blog"})
        ctx["jsonld"] = [
            {"@context": "https://schema.org", **_provider(base), "description": lang["description"],
             "makesOffer": [_offer(lang, slug, s, base) for s in content.SERVICES]},
            A._faq_jsonld(faq),
            A._breadcrumb_jsonld(base, [("Kauli", "/"), (lang["name"], f"/{slug}")]),
        ]
        return A.templates.TemplateResponse(request, "language_hub.html", ctx)
    hub.__name__ = f"language_hub_{slug}"
    return hub


def _service_handler(slug: str, service: str):
    def page(request: Request):
        lang = content.LANGUAGES[slug]
        spec = lang["services"][service]
        ctx = _context(request, lang, f"/{slug}/{service}", spec["title"], spec["description"])
        base, prices = ctx["base_url"], ctx["prices"]
        faq = _faq(spec["faq"], prices)
        sibs = [{"slug": s, "label": content.SERVICE_LABELS[s], "href": f"/{slug}/{s}"}
                for s in content.SERVICES if s != service]
        keywords = spec["keywords"] if service != "subtitles" else lang["keywords"]
        ctx.update({"service": service, "spec": spec, "faq": faq, "siblings": sibs,
                    "price_line": _fill(spec["price_line"], prices), "posts": _posts(keywords, 3),
                    "blog_href": f"/{slug}/blog", "hub_href": f"/{slug}"})
        name = f"{lang['name']} {content.SERVICE_LABELS[service].lower()}"
        ctx["jsonld"] = [
            {"@context": "https://schema.org", "@type": "Service", "name": name, "serviceType": name,
             "description": spec["description"], "url": f"{base}/{slug}/{service}", "provider": _provider(base),
             "areaServed": {"@type": "Country", "name": "Kenya"}, "availableLanguage": lang["name"]},
            A._faq_jsonld(faq),
            A._breadcrumb_jsonld(base, [("Kauli", "/"), (lang["name"], f"/{slug}"),
                                        (content.SERVICE_LABELS[service], f"/{slug}/{service}")]),
        ]
        return A.templates.TemplateResponse(request, "language_service.html", ctx)
    page.__name__ = f"language_service_{slug}_{service}"
    return page


def _blog_handler(slug: str):
    def blog(request: Request):
        lang = content.LANGUAGES[slug]
        title = f"{lang['name']} Transcription and Translation Guides"
        desc = (f"Practical {lang['name']} transcription, translation, subtitle and dubbing guides from the Kauli "
                f"team in Nairobi: spelling, dialects, costs and publishing.")
        ctx = _context(request, lang, f"/{slug}/blog", title, desc)
        base = ctx["base_url"]
        posts = _posts(lang["keywords"])
        ctx.update({"posts": posts, "hub_href": f"/{slug}",
                    "filters": [s for s in content.SERVICES if any(s in p["services"] for p in posts)]})
        ctx["jsonld"] = [
            {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "url": f"{base}/{slug}/blog",
             "description": desc, "isPartOf": {"@type": "WebSite", "name": "Kauli", "url": f"{base}/"},
             "hasPart": [_posting(p, base) for p in posts]},
            A._breadcrumb_jsonld(base, [("Kauli", "/"), (lang["name"], f"/{slug}"), ("Guides", f"/{slug}/blog")]),
        ]
        return A.templates.TemplateResponse(request, "language_blog.html", ctx)
    blog.__name__ = f"language_blog_{slug}"
    return blog

