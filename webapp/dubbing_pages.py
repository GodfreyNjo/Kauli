"""The public dubbing pages: the four levels, and the inquiry form behind the quote button."""
from __future__ import annotations

import html

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, dubbing_services, ga_events, notifications, rate_limit, sales_db

router = APIRouter()
A = None

TITLE = "Dubbing services and pricing: AI to studio quality"
DESCRIPTION = ("Four levels of dubbing for creators, brands, agencies and film and television: Instant AI, Reviewed, "
               "Professional and Studio. Order online or ask for a quote.")
CONTENT_TYPES = {"film_tv": "Film or TV drama", "documentary": "Documentary", "reality": "Reality or entertainment",
                 "corporate": "Corporate or training", "creator": "YouTube or creator content",
                 "podcast": "Podcast", "other": "Something else"}
VOICES = {"ai": "AI voices", "actors": "Human voice actors", "clone": "Our speakers' own voices (with their consent)",
          "unsure": "Not sure yet"}
DELIVERABLES = {"mix": "Final mixed audio or video", "stems": "Separate voice and music tracks",
                "subtitles": "Subtitles", "script": "Dubbing script"}
FIELD_LIMITS = {"name": 120, "email": 200, "company": 160, "country": 80, "content_type": 40, "source_lang": 60,
                "target_langs": 200, "minutes": 12, "episodes": 12, "level": 40, "voices": 40, "deadline": 80,
                "message": 3000}


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def sitemap_entries(base: str) -> list[tuple[str, str]]:
    return [(f"{base}/dubbing", "0.8"), (f"{base}/dubbing/quote", "0.5")]


@router.get("/dubbing", response_class=HTMLResponse)
def dubbing(request: Request):
    base, market = A._site_base(request), A._display_market(request)
    levels = [{"level": level, "price": None if level.quoted else dubbing_services.rate(level.key, market)}
              for level in dubbing_services.LEVELS]
    return A.templates.TemplateResponse(request, "dubbing.html", {
        **A._marketing_context(home="/", market=market), "title": TITLE, "description": DESCRIPTION, "levels": levels,
        "jsonld": [A._breadcrumb_jsonld(base, [("Kauli", "/"), ("Dubbing", "/dubbing")])]})


def _form_page(request: Request, form: dict, error: str | None = None, status: int = 200):
    return A.templates.TemplateResponse(request, "dubbing_quote.html", {
        **A._marketing_context(home="/"), "form": form, "error": error, "content_types": CONTENT_TYPES,
        "voices": VOICES, "deliverables": DELIVERABLES, "levels": dubbing_services.LEVELS,
        "sent": request.query_params.get("sent") == "1"}, status_code=status)


@router.get("/dubbing/quote", response_class=HTMLResponse)
def quote_form(request: Request, level: str = ""):
    return _form_page(request, {"level": level, "deliverables": ["mix"]})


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
    ]
    return "\n".join(lines + (["", form["message"]] if form["message"] else []))


def _record(request: Request, form: dict) -> str:
    lead_id = db.create_lead(form["name"], form["email"], None, form["company"] or None, _summary(form), None,
                             source="dubbing", volume_estimate=f"{form['episodes'] or 1} x {form['minutes']} min",
                             org_type=form["content_type"] or None,
                             personal_email_flag=A._is_personal_email_domain(form["email"]))
    sales_db.save_inquiry(lead_id, form)
    link = f"{A._site_base(request)}/staff/leads/{lead_id}"
    notifications.notify_staff(f"Dubbing quote request: {form['company'] or form['name']}",
                               f"{html.escape(_summary(form), quote=False)}\n\n{link}")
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
    _record(request, form)
    ga_events.send_event(ga_events.client_id_from_request(request), "generate_lead", {"kind": "dubbing"})
    return RedirectResponse("/dubbing/quote?sent=1", status_code=303)
