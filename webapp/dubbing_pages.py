"""The dubbing page (levels, prices, how a project runs) and the quote request behind its button."""
from __future__ import annotations

import html
import re

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, dubbing_services, email_check, ga_events, mailer, notifications, quote_funnel, rate_limit
from . import resource_videos, sales_db

router = APIRouter()
A = None

CONTENT_TYPES = {"film_tv": "Film or TV drama", "documentary": "Documentary", "reality": "Reality or entertainment",
                 "corporate": "Corporate or training", "creator": "YouTube or creator content",
                 "podcast": "Podcast", "other": "Something else"}
VOICES = {"ai": "AI voices", "actors": "Human voice actors", "clone": "Our speakers' own voices (with their consent)",
          "unsure": "Not sure yet"}
DELIVERABLES = {"mix": "Final mixed audio or video", "stems": "Separate voice and music tracks",
                "subtitles": "Subtitles", "script": "Dubbing script"}
FIELD_LIMITS = {"name": 120, "email": 200, "company": 160, "country": 80, "content_type": 40, "source_lang": 60,
                "target_langs": 200, "minutes": 12, "episodes": 12, "level": 40, "voices": 40, "deadline": 80,
                "message": 3000, "wants_demo": 3}


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def sitemap_entries(base: str) -> list[tuple[str, str]]:
    return [(f"{base}/dubbing/quote", "0.5")]


HOW_IT_WORKS = (
    ("Tell us about the project", "Order online, or send a quote request with your languages, length and deadline."),
    ("Get a written quote", "A clear price, the work it covers and the terms, on a private page you can accept."),
    ("Sign and start", "Sign the agreement online, pay to start and send your files."),
    ("We dub and check", "Translation, voices, direction and mixing, checked by people at the level you chose."),
    ("Review your delivery", "Download the mix, tracks, subtitles and script. Accept it or ask for changes."),
    ("Done", "Pay the balance and tell us how it went."),
)
QUESTIONS = (
    ("What do I need to send?", "The video, and where you have them the script, names and spellings, and separate "
                                "music and effects tracks."),
    ("Can you use our speakers' own voices?", "Yes, when each speaker has given written consent. Without it we use "
                                              "other voices or voice actors."),
    ("How long does it take?", "Online orders show the time before you pay. Quoted projects have dates in the quote."),
    ("Do you do lip-sync or 5.1 surround?", "Not today. We match timing to the speech and deliver stereo."),
    ("What if something is not right?", "Ask for changes from your project page. Quoted projects include two rounds."),
    ("Is our material kept private?", "Yes. We sign a confidentiality agreement and use your material only for your "
                                      "project."),
)


def _levels(market: str) -> list[dict]:
    return [{"level": level, "price": None if level.quoted else dubbing_services.rate(level.key, market)}
            for level in dubbing_services.LEVELS]


def _offers(base: str, levels: list[dict]) -> dict:
    """The levels as structured data, so search engines and AI assistants read the same names and prices."""
    offers = []
    for row in levels:
        offer = {"@type": "Offer", "name": f"{row['level'].name} dubbing", "description": row["level"].summary,
                 "url": f"{base}/dubbing"}
        if row["price"] is not None:
            offer["priceSpecification"] = {"@type": "UnitPriceSpecification", "price": f"{row['price']:.2f}",
                                           "priceCurrency": "USD", "unitText": "audio minute per language"}
        offers.append(offer)
    return {"@context": "https://schema.org", "@type": "Service", "name": "Kauli dubbing", "serviceType": "Dubbing",
            "provider": {"@type": "Organization", "name": "Kauli", "url": f"{base}/"}, "url": f"{base}/dubbing",
            "hasOfferCatalog": {"@type": "OfferCatalog", "name": "Dubbing levels", "itemListElement": offers}}


def llms_lines(base: str) -> str:
    """The dubbing levels and prices for llms-full.txt."""
    lines = [f"## Dubbing levels (page: {base}/dubbing)"]
    for row in _levels("intl"):
        level = row["level"]
        price = "quoted per project" if row["price"] is None else f"${row['price']:.2f} per audio minute per language"
        lines.append(f"- {level.name} ({level.made_for.lower()}): {price}. {level.summary}")
    lines.append(f"Film, series and long-form projects: written quote at {base}/dubbing/quote ; a short demo on your "
                 f"own file can be requested at {base}/dubbing/quote?demo=1 . "
                 "Lip-sync and 5.1 surround are not offered.")
    return "\n".join(lines) + "\n\n"


@router.get("/dubbing", response_class=HTMLResponse)
def dubbing(request: Request):
    base, levels = A._site_base(request), _levels(A._display_market(request))
    page = A.SOLUTION_PAGES["video-dubbing"]
    page = {**page, "faq": page["faq"] + [{"q": q, "a": a} for q, a in QUESTIONS]}
    return A.render_solution(request, "video-dubbing", page, levels=levels, how=HOW_IT_WORKS,
                             offers=_offers(base, levels), promo=resource_videos.public("promo-dubbing"))


def _form_page(request: Request, form: dict, error: str | None = None, status: int = 200, step: str = "details"):
    return A.templates.TemplateResponse(request, "dubbing_quote.html", {
        **A._marketing_context(home="/"), "form": form, "error": error, "content_types": CONTENT_TYPES,
        "voices": VOICES, "deliverables": DELIVERABLES, "levels": dubbing_services.LEVELS, "step": step,
        "sent": request.query_params.get("sent") == "1"}, status_code=status)


@router.get("/dubbing/quote", response_class=HTMLResponse)
def quote_form(request: Request, level: str = "", demo: str = "", new: str = ""):
    draft = None if new else quote_funnel.current(request, A._session_secret)
    form = {"level": level or (draft or {}).get("level", ""), "deliverables": ["mix"],
            "wants_demo": demo or (draft or {}).get("wants_demo", ""), "email": (draft or {}).get("email", "")}
    return _form_page(request, form, step="details" if draft else "email")


@router.post("/dubbing/quote/start")
def start_quote(request: Request, email: str = Form(""), level: str = Form(""), wants_demo: str = Form(""),
                website: str = Form("")):
    if website.strip():                                  # a field people never see: only a bot fills it
        return RedirectResponse("/dubbing/quote?sent=1", status_code=303)
    form = {"email": email.strip().lower()[:200], "wants_demo": "1" if wants_demo else "",
            "level": level if level in dubbing_services.LEVEL_BY_KEY else ""}
    allowed, retry_after = rate_limit.check(f"dubstart:{rate_limit.client_ip(request)}", limit=5, window_s=600)
    if not allowed:
        return _form_page(request, form, f"Too many tries. Try again in {retry_after // 60 + 1} minute(s).", 429,
                          step="email")
    problem = email_check.problem(form["email"])
    if problem:
        return _form_page(request, form, problem, 400, step="email")
    lead_id = quote_funnel.start(form["email"], form["level"], form["wants_demo"],
                                 A._is_personal_email_domain(form["email"]))
    ga_events.send_event(ga_events.client_id_from_request(request), "begin_lead", {"kind": "dubbing"})
    reply = RedirectResponse("/dubbing/quote", status_code=303)
    quote_funnel.remember(reply, request, A._session_secret, lead_id)
    return reply


def _problem(form: dict) -> str | None:
    if not form["name"] or "@" not in form["email"] or "." not in form["email"].split("@")[-1]:
        return "Please enter your name and a valid email address."
    if not form["target_langs"] or not form["minutes"]:
        return "Please tell us the languages you need and how long each video is."
    return None


def _summary(form: dict) -> str:
    wanted = dubbing_services.LEVEL_BY_KEY.get(form["level"])
    lines = [
        f"Content: {CONTENT_TYPES.get(form['content_type'], '-')}",
        f"Languages: {form['source_lang'] or '-'} to {form['target_langs']}",
        f"Length: {form['minutes']} minutes each, {form['episodes'] or '1'} video(s) or episode(s)",
        f"Level: {wanted.name if wanted else 'Not sure'}   Voices: {VOICES.get(form['voices'], '-')}",
        f"Files wanted: {', '.join(DELIVERABLES[d] for d in form['deliverables']) or '-'}",
        f"Needed by: {form['deadline'] or '-'}   Country: {form['country'] or '-'}",
        f"Wants a demo on their own file first: {'YES' if form.get('wants_demo') else 'no'}",
    ]
    return "\n".join(lines + (["", form["message"]] if form["message"] else []))


def _acknowledge(email: str) -> None:
    """Tell the person their request arrived. Nothing they typed goes into this message."""
    if mailer.email_configured():
        inner = ("<p>Thank you. We have your dubbing request and will reply with questions or a written quote.</p>"
                 "<p>If you think of anything else, such as a script, a glossary or a deadline, reply to this "
                 "email.</p>")
        mailer.send_as("team", email, "We have your dubbing request",
                       mailer.wrap_email_html(inner, title="We have your dubbing request", signoff="Kauli Team"))


def _number(value: str) -> float:
    found = re.search(r"\d+(?:\.\d+)?", value or "")
    return float(found.group()) if found else 0.0


def _rough_value(form: dict) -> str:
    """For staff, to see which requests to answer first: the work at the rates a quote starts with."""
    minutes = _number(form["minutes"]) * (_number(form["episodes"]) or 1)
    languages = len([p for p in re.split(r",|;|/|\band\b|&", form["target_langs"]) if p.strip()]) or 1
    level = form["level"] or "professional"
    value = minutes * languages * dubbing_services.rate(level)
    if not value:
        return ""
    return f"Rough value at starting rates: ${value:,.0f} ({minutes:g} min x {languages} language(s), {level})"


def _record(request: Request, form: dict, draft: dict | None) -> str:
    details = {"name": form["name"], "email": form["email"], "company": form["company"] or None,
               "message": _summary(form), "volume_estimate": f"{form['episodes'] or 1} x {form['minutes']} min",
               "org_type": form["content_type"] or None,
               "personal_email_flag": int(A._is_personal_email_domain(form["email"]))}
    if draft:
        lead_id = draft["lead_id"]
        quote_funnel.complete(lead_id, details)
    else:
        lead_id = db.create_lead(details.pop("name"), details.pop("email"), None, details.pop("company"),
                                 details.pop("message"), None, source="dubbing", **details)
    sales_db.save_inquiry(lead_id, form)
    link = f"{A._site_base(request)}/staff/leads/{lead_id}"
    body = "\n".join(part for part in (_rough_value(form), _summary(form)) if part)
    notifications.notify_staff(f"Dubbing quote request: {form['company'] or form['name']}",
                               f"{html.escape(body, quote=False)}\n\n{link}")
    db.notify_all_staff("lead", f"Dubbing quote request from {form['company'] or form['name']}",
                        link=f"/staff/leads/{lead_id}")
    return lead_id


@router.post("/dubbing/quote")
async def send_quote_request(request: Request, website: str = Form("")):
    if website.strip():                                  # a field people never see: only a bot fills it
        return RedirectResponse("/dubbing/quote?sent=1", status_code=303)
    data = await request.form()
    form = {name: str(data.get(name) or "").strip()[:limit] for name, limit in FIELD_LIMITS.items()}
    form["email"] = form["email"].lower()
    form["deliverables"] = [d for d in data.getlist("deliverables") if d in DELIVERABLES]
    allowed, retry_after = rate_limit.check(f"dubquote:{rate_limit.client_ip(request)}", limit=5, window_s=600)
    if not allowed:
        return _form_page(request, form, f"Too many requests. Try again in {retry_after // 60 + 1} minute(s).", 429)
    problem = _problem(form)
    if problem:
        return _form_page(request, form, problem, 400)
    _record(request, form, quote_funnel.current(request, A._session_secret))
    _acknowledge(form["email"])
    ga_events.send_event(ga_events.client_id_from_request(request), "generate_lead", {"kind": "dubbing"})
    reply = RedirectResponse("/dubbing/quote?sent=1", status_code=303)
    quote_funnel.forget(reply)
    return reply
