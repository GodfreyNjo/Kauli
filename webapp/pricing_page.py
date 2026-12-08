"""/pricing: the full price list on its own page, so a visitor, an ad or a search result can link to it.

The calculator, Instant AI and human review, the optional extras and the monthly plans all come from the same price
card as the order form (templates/_pricing_full.html); the home page shows a short version (_pricing_teaser.html) that
links here.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

router = APIRouter()
A = None
TITLE = "Pricing: Transcription, Subtitles, Translation and Dubbing"
DESCRIPTION = ("Pay per audio-minute with no subscription: Instant AI from under a cent a minute, human review in "
               "selected languages, and optional monthly plans. First minutes free every month.")


def faq(free_minutes: int, card: dict | None = None) -> list[tuple[str, str]]:
    questions = _questions(free_minutes)
    dub = (card or {}).get("dub")
    if dub:
        questions.insert(4, ("How much does dubbing cost?",
                             f"Instant AI dubbing is ${dub['ai']:.2f} and reviewed dubbing ${dub['human']:.2f} per "
                             "audio-minute, for each language. Professional and Studio dubbing, with voices cast and "
                             "directed, are quoted for your project."))
    return questions


def _questions(free_minutes: int) -> list[tuple[str, str]]:
    return [
        ("Is there a free plan?",
         f"Yes. Your first {free_minutes} minutes of Instant AI transcription are free every month, with no card. "
         "Free minutes cover processing and reading; to download or edit a result you pay for that order."),
        ("Do I need a subscription?",
         "No. You pay for each order as you go. Monthly plans are optional and include minutes every month."),
        ("When do I see the price?",
         "Before you pay. Your order shows the exact price for your file, language and service, and nothing is "
         "charged until you confirm."),
        ("How accurate is it?",
         "Instant AI is about 90% accurate on clear audio and is not reviewed by a person. Human review adds an "
         "editor who checks it against the audio, for up to 99% accuracy."),
        ("What if I am not happy with an order?",
         "If an order did not meet what was promised, tell us and we make it right: a redo, a credit toward your "
         "next order, or a refund, decided case by case."),
        ("How do I pay?",
         "By card through Paystack. If you need an invoice or volume pricing, talk to us."),
    ]


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


@router.get("/pricing", response_class=HTMLResponse)
def pricing(request: Request):
    redirect = A._logged_in_redirect(request)
    if redirect:
        return redirect
    base = A._site_base(request)
    ctx = A._marketing_context(home="/", market=A._display_market(request))
    questions = faq(int(ctx["free_minutes"]), ctx["price_card"])
    crumbs = A._breadcrumb_jsonld(base, [("Kauli", "/"), ("Pricing", "/pricing")])
    return A.templates.TemplateResponse(request, "pricing.html", {
        **ctx, "title": TITLE, "description": DESCRIPTION, "pricing_faq": questions,
        "jsonld": [A._faq_jsonld(questions), crumbs]})
