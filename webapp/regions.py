"""Regional hubs: /regions and /regions/<region>.

Each hub lists the languages Kauli works in for one part of the world, says where they are spoken and links to each
language's own page, so a visitor (and a search engine) can move from "transcription for <region>" to the exact
language.
Nothing here claims an office, a team or a service that does not exist: Kauli is an online service, and the hub says so.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from . import language_profiles as lp
from . import seo_languages

router = APIRouter()
A = None
PRICE_LINE = ("Starting at $0: your first minutes are free, then it is priced per audio-minute and shown "
              "before you order.")


def register(app_module) -> None:
    global A
    A = app_module
    app_module.templates.env.globals["region_links"] = [(slug, name) for slug, (name, _i, _c) in lp.REGIONS.items()]
    app_module.app.include_router(router)


def _rows(codes) -> list[dict]:
    """One row per language in the region: its name, its own name, where it is spoken and the page for it."""
    rows = []
    for code in codes:
        label = A.AI_ONLY_LANGUAGES[code]
        rows.append({"label": seo_languages.display_name(label), "autonym": seo_languages.LANGUAGE_FACTS[code][0],
                     "where": lp.PROFILES[code][0], "url": f"/transcribe/{seo_languages.slugify(label)}"})
    return sorted(rows, key=lambda r: r["label"])


def _core_rows(slug: str) -> list[dict]:
    """Swahili and Kikuyu, which a person checks, sit with Africa."""
    if slug != "africa":
        return []
    return [{"label": r[1], "autonym": r[2], "where": r[3], "url": r[5], "note": r[4]}
            for r in A._CORE_LANGUAGE_ROWS if r[0] in ("sw", "ki")]


def _faq(name: str, rows: list[dict]) -> list[tuple[str, str]]:
    labels = [r["label"] for r in rows]
    names = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + f" and {labels[-1]}"
    return [
        (f"Which languages from {name} can Kauli transcribe?",
         f"Kauli transcribes {names} with Instant AI. Each language has its own page with where it is spoken."),
        (f"Do I have to be in {name} to use Kauli?",
         "No. Kauli is an online service: upload a recording from anywhere, and download the transcript as Word, "
         "text or SRT."),
        (f"How much does transcription for {name} cost?", PRICE_LINE),
    ]


def _structured_data(base: str, slug: str, name: str, page: dict, rows: list[dict], faq) -> list[dict]:
    items = [{"@type": "ListItem", "position": i + 1, "name": r["label"], "url": f"{base}{r['url']}"}
             for i, r in enumerate(rows)]
    return [{"@context": "https://schema.org", "@type": "CollectionPage", "name": page["title"],
             "url": f"{base}/regions/{slug}", "description": page["description"], "inLanguage": "en",
             "mainEntity": {"@type": "ItemList", "numberOfItems": len(rows), "itemListElement": items}},
            A._faq_jsonld(faq),
            A._breadcrumb_jsonld(base, [("Kauli", "/"), ("Languages", "/languages"), (name, f"/regions/{slug}")])]


def _hub(request: Request, slug: str):
    name, intro, codes = lp.REGIONS[slug]
    rows, core = _rows(codes), _core_rows(slug)
    faq = _faq(name, core + rows)
    first = ", ".join(r["label"] for r in (core + rows)[:6])
    page = {"title": f"Transcription for {name[0].upper() + name[1:]}: {len(rows) + len(core)} Languages",
            "description": lp.fit(f"Audio and video transcription for {name}: {first} and more. Online, from anywhere. "
                                  "First minutes free."),
            "h1": f"Audio and video transcription for {name}", "lede": intro}
    others = [(s, n) for s, (n, _i, _c) in lp.REGIONS.items() if s != slug]
    return A.templates.TemplateResponse(request, "region.html", {
        **A._marketing_context(home="/", market=A._display_market(request)),
        "page": page, "rows": rows, "core": core, "faq": faq, "others": others, "slug": slug,
        "jsonld": _structured_data(A._site_base(request), slug, name, page, core + rows, faq)})


@router.get("/regions/{slug}", response_class=HTMLResponse)
def region_page(request: Request, slug: str):
    if slug not in lp.REGIONS:
        return HTMLResponse("Page not found.", status_code=404)
    redirect = A._logged_in_redirect(request)
    return redirect or _hub(request, slug)


@router.get("/regions", response_class=HTMLResponse)
def regions_index(request: Request):
    redirect = A._logged_in_redirect(request)
    if redirect:
        return redirect
    base = A._site_base(request)
    items = [{"slug": s, "title": n[0].upper() + n[1:], "intro": i, "count": len(c) + len(_core_rows(s))}
             for s, (n, i, c) in lp.REGIONS.items()]
    desc = ("Audio and video transcription for every part of the world, with the languages Kauli works in for "
            "each region.")
    ld = [A._breadcrumb_jsonld(base, [("Kauli", "/"), ("Languages", "/languages"), ("Regions", "/regions")])]
    return A.templates.TemplateResponse(request, "regions_index.html", {
        **A._marketing_context(home="/", market=A._display_market(request)), "items": items, "description": desc,
        "jsonld": ld})
