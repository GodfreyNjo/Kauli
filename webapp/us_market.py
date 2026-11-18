"""/us: one page for customers in the United States.

Everything on it is already true of the product today: prices are in US dollars, the first minutes are free, a person
can check the work in the languages that offer human review, and there is an office in Dallas, Texas. It says what US
customers use Kauli for and links the pages that go deeper. On compliance (ADA, Section 508, WCAG) it says only what
captions can and cannot do, and that it is not legal advice.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from . import language_profiles as lp
from . import locations, seo_languages

router = APIRouter()
A = None
TITLE = "Transcription, Captions and Translation in the United States"
DESCRIPTION = ("Audio and video transcription, captions, subtitles and translation priced in US dollars, with an "
               "office in Dallas, Texas. First minutes free.")
LEDE = ("Turn audio and video into transcripts, captions and subtitles. Start for free, pay in USD, and add a human "
        "review when accuracy matters.")

CREATORS = "/blog/add-captions-and-dub-videos-for-tiktok-reels-and-shorts"
# (icon paths, name, one line, page): what US customers use Kauli for, in three groups
WORK = [
    ('<path d="m2.5 9 9.5-5 9.5 5-9.5 5z"/><path d="M6.5 11.5V16c0 1.4 2.5 3 5.5 3s5.5-1.6 5.5-3v-4.5"/>',
     "Education", "Lectures, courses and accessibility.", "/solutions/e-learning"),
    ('<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="m10 9 5 3-5 3z"/>',
     "Media & Creators", "Interviews, podcasts and social video.", CREATORS),
    ('<path d="M3 10 12 4l9 6M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 20h18"/>',
     "Enterprise & Nonprofits", "Meetings, events and multilingual content.", "/solutions/ngos"),
]
ALSO = [("Captions for accessibility", "/solutions/accessibility-compliance"),
        ("Spanish and English together", "/transcribe/spanish"),
        ("Newsrooms and media", "/solutions/media-broadcast")]
CHIP_CODES = ("es", "en", "fr", "zh", "pt")

FAQ = [
    ("Do you charge in US dollars?",
     "Yes. Prices are in US dollars per audio-minute and are shown before you order. Your first minutes are free, "
     "and no subscription is required."),
    ("Are your captions ADA compliant?",
     "Captions are one part of making video accessible, and whether a video meets a rule depends on the rule that "
     "applies to you and on the captions being accurate, in sync and complete. Instant AI is machine transcription "
     "that is not reviewed by a person, so check it, or add human review where the language offers it. Kauli does "
     "not certify compliance, and this is not legal advice."),
    ("Can you transcribe Spanish?",
     "Yes. Choose Spanish as the spoken language and Instant AI transcribes it. You can also translate it to "
     "English. See the Spanish page for what is available."),
    ("Do you provide certified translations?",
     "No. Kauli is built for audio and video, and it does not issue certified or sworn translations. If an agency "
     "or court asks for one, ask them what they accept."),
    ("Where is Kauli based?",
     "Kauli has offices in Dallas, Texas, and Nairobi, Kenya, and it is an online service: you can upload from "
     "anywhere in the United States."),
    ("Which files can I download?",
     "Transcripts as Word, PDF, text or CSV, subtitles as SRT, VTT, SBV or TTML, and your video with the captions "
     "burned in."),
]


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def community_languages() -> list[dict]:
    """The languages with large communities in the US, from the language profiles (where they say so)."""
    rows = []
    for code, (where, _script, _varieties, abroad) in lp.PROFILES.items():
        if "United States" in abroad or "the United States" in where:
            label = A.AI_ONLY_LANGUAGES[code]
            rows.append({"label": seo_languages.display_name(label),
                         "url": f"/transcribe/{seo_languages.slugify(label)}"})
    return sorted(rows, key=lambda r: r["label"])


def chips() -> list[tuple[str, str]]:
    """The languages shown as chips on the page: (name, the page for it)."""
    slug_by_code = {code: slug for slug, code in A.AI_LANGUAGE_SLUGS.items()}
    rows = []
    for code in CHIP_CODES:
        if code not in A.LANGUAGE_NAMES:
            continue
        href = ("/solutions/audio-to-text" if code == "en"
                else f"/transcribe/{slug_by_code[code]}" if code in slug_by_code else "/languages")
        rows.append((seo_languages.display_name(A.LANGUAGE_NAMES[code]), href))
    return rows


def _structured_data(base: str) -> list[dict]:
    service = {"@context": "https://schema.org", "@type": "Service", "name": TITLE, "url": f"{base}/us",
               "description": DESCRIPTION, "inLanguage": "en-US",
               "provider": {"@type": "Organization", "name": "Kauli", "url": f"{base}/"},
               "areaServed": {"@type": "Country", "name": "United States"},
               "serviceType": "Transcription, captioning and translation",
               "offers": {"@type": "Offer", "priceCurrency": "USD",
                          "description": "Priced per audio-minute, with the first minutes free."}}
    crumbs = A._breadcrumb_jsonld(base, [("Kauli", "/"), ("United States", "/us")])
    return [service, A._faq_jsonld(FAQ), crumbs]


@router.get("/us", response_class=HTMLResponse)
def us_page(request: Request):
    redirect = A._logged_in_redirect(request)
    if redirect:
        return redirect
    base = A._site_base(request)
    return A.templates.TemplateResponse(request, "us_market.html", {
        **A._marketing_context(home="/", market="intl"),
        "title": TITLE, "description": DESCRIPTION, "lede": LEDE, "work": WORK, "also": ALSO, "chips": chips(),
        "faq": FAQ, "languages": community_languages(), "office": locations.OFFICES["dallas"],
        "jsonld": _structured_data(base)})
