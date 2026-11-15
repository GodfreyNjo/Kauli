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
LEDE = ("Upload audio or video and get transcripts, captions and subtitles in minutes, priced in US dollars. Use "
        "Instant AI for speed, and add a person to check the work where it has to be right.")

CREATORS = "/blog/add-captions-and-dub-videos-for-tiktok-reels-and-shorts"
USES = [
    ("Captions for accessibility",
     "Captions and transcripts for schools, public agencies and businesses, in SRT, VTT and Word.",
     "/solutions/accessibility-compliance"),
    ("Creators and podcasters",
     "Captions with one big word at a time, sized for TikTok, Reels and Shorts, and transcripts for every episode.",
     CREATORS),
    ("Spanish and English together",
     "Transcribe Spanish, and translate it to English subtitles, or the other way round.", "/transcribe/spanish"),
    ("Courses and universities",
     "Transcripts, captions and translations for lectures and course videos.", "/solutions/e-learning"),
    ("Nonprofits, churches and community groups",
     "Subtitle sermons, meetings and events so more people can follow.", "/solutions/ngos"),
    ("Newsrooms and media",
     "Fast transcripts and captions for interviews and broadcast.", "/solutions/media-broadcast"),
]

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
        "title": TITLE, "description": DESCRIPTION, "lede": LEDE, "uses": USES, "faq": FAQ,
        "languages": community_languages(), "office": locations.OFFICES["dallas"],
        "jsonld": _structured_data(base)})
