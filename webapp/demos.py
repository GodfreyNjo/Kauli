"""Demos for prospects who ask for one: a short piece of their own file, dubbed in several versions, so they can judge
before ordering the full work.

Staff start a demo and send the private link. The prospect confirms they have the right to the material and sends a
file; only the first few minutes from where they point are kept. Staff make versions (levels and voices), finish them
in the usual editors, check them against the test list and publish watermarked samples. The prospect scores each one
and approves one, which becomes a draft quote. Everything is removed after 30 days.
"""
from __future__ import annotations

import html
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from . import db, demo_media, demo_orders, demos_db, dubbing_services, mailer, notifications, rate_limit, sales_db
from . import upload_security

router = APIRouter()
A = None
MAX_UPLOAD_BYTES = 95 * 1024 * 1024          # what one upload through the website can carry
MAX_MINUTES = 5
MAX_VARIANTS = 4
SCORES = {"accuracy": "Translation accuracy", "voices": "Voices", "timing": "Timing",
          "emotion": "Emotion and delivery", "mix": "Sound mix"}
# what staff check on every version before the prospect sees it
CHECKS = {"names": "Names, numbers and dates are right", "overlap": "Overlapping or fast speech is handled",
          "music": "Music and effects are kept", "emotion": "Laughter and emotion come through",
          "switching": "Mixed languages are understood", "bleed": "No original speech is heard underneath",
          "loudness": "Loudness is even", "subtitles": "Subtitles match what is said"}
UPLOADABLE = re.compile(r"\.(mp4|mov|mkv|webm|m4v|mp3|wav|m4a|aac|flac|ogg)$", re.I)


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


def _login() -> RedirectResponse:
    return RedirectResponse("/login", status_code=303)


def _targets() -> dict:
    """The languages a demo can be dubbed into (Kikuyu has no synthetic voice)."""
    return {code: name for code, name in A.LANGUAGE_NAMES.items() if code != "ki"}


def _folder(demo: dict) -> Path:
    path = A.OUTPUT_DIR / "demos" / demo["id"]
    path.mkdir(parents=True, exist_ok=True)
    return path


def _tell_staff(request: Request, demo: dict, what: str) -> None:
    who = demo["company"] or demo["client_name"]
    link = f"{A._site_base(request)}/staff/demos/{demo['id']}"
    notifications.notify_staff(f"Demo: {who} {what}", html.escape(f"{who} {what}.") + f"\n{link}")
    db.notify_all_staff("lead", f"Demo: {who} {what}", link=f"/staff/demos/{demo['id']}")


def _gone() -> HTMLResponse:
    return HTMLResponse("This demo is not available. Ask us for a new one.", status_code=404)


def _open_demo(request: Request, token: str):
    """The demo behind a client's link while it is live, else None."""
    allowed, _retry = rate_limit.check(f"demo-page:{rate_limit.client_ip(request)}", limit=120, window_s=600)
    demo = demos_db.by_token(token) if allowed else None
    return demo if demo and not demo["expired"] else None


# ------------------------------------------------------------------------------------------------ staff
@router.get("/staff/demos", response_class=HTMLResponse)
def board(request: Request, lead: str = "", error: str = ""):
    user = _staff(request)
    if not user:
        return _login()
    found = db.get_lead(lead) if lead else None
    asked = sales_db.inquiry_for(lead) if lead else None
    blank = {"lead_id": lead, "client_name": found["name"] if found else "",
             "client_email": found["email"] if found else "", "company": (found["company"] or "") if found else "",
             "source_lang": (asked or {}).get("source_lang", ""), "target_lang": (asked or {}).get("target_langs", "")}
    return A.templates.TemplateResponse(request, "staff_demos.html", {
        "user": user, "demos": demos_db.everything(), "blank": blank, "error": error,
        "languages": A.SOURCE_LANGUAGES, "targets": _targets(), "most": MAX_MINUTES})


def _minutes(value: str) -> float:
    try:
        return min(MAX_MINUTES, max(0.5, float(value)))
    except ValueError:
        return 3.0


@router.post("/staff/demos")
def start(request: Request, client_name: str = Form(""), client_email: str = Form(""), company: str = Form(""),
          source_lang: str = Form(""), target_lang: str = Form(""), minutes: str = Form("3"),
          lead_id: str = Form("")):
    user = _staff(request)
    if not user:
        return _login()
    if not client_name.strip() or "@" not in client_email or source_lang == target_lang \
            or source_lang not in A.SOURCE_LANGUAGES or target_lang not in _targets():
        return RedirectResponse("/staff/demos?error=Add+the+name,+email+and+two+different+languages.", status_code=303)
    demo_id = demos_db.create({
        "client_name": client_name.strip()[:120], "client_email": client_email.strip().lower()[:200],
        "company": company.strip()[:160], "source_lang": source_lang, "target_lang": target_lang,
        "minutes_limit": _minutes(minutes), "lead_id": lead_id.strip()[:40] or None}, user["id"])
    return RedirectResponse(f"/staff/demos/{demo_id}", status_code=303)


def _states(demo: dict) -> list[dict]:
    """The versions with where their job has got to."""
    out = []
    for variant in demo["variants"]:
        order = db.get_order(variant["order_id"])
        ready = bool(order) and (Path(order["outdir"]) / f"dub_{order['target_lang']}.wav").exists()
        out.append({**variant, "status": order["status"] if order else "removed", "ready": ready})
    return out


@router.get("/staff/demos/{demo_id}", response_class=HTMLResponse)
def staff_demo(request: Request, demo_id: str, notice: str = ""):
    user = _staff(request)
    demo = demos_db.get(demo_id) if user else None
    if not demo:
        return _login() if not user else HTMLResponse("Demo not found.", status_code=404)
    return A.templates.TemplateResponse(request, "staff_demo.html", {
        "user": user, "d": demo, "variants": _states(demo), "levels": dubbing_services.LEVEL_BY_KEY,
        "checks": CHECKS, "scores": SCORES, "link": f"{A._site_base(request)}/d/{demo['token']}", "notice": notice,
        "voices": A._premium_voices(), "most": MAX_VARIANTS})


@router.post("/staff/demos/{demo_id}/invite")
def invite(request: Request, demo_id: str):
    if not _staff(request):
        return _login()
    demo = demos_db.get(demo_id)
    link = f"{A._site_base(request)}/d/{demo['token']}"
    sent = False
    if mailer.email_configured():
        inner = (f"<p>Hello {html.escape(demo['client_name'])},</p>"
                 "<p>Your demo page is ready. Send us a short piece of your own video there and we will dub it for you "
                 "to judge.</p>")
        sent, _detail = mailer.send_as(
            "team", demo["client_email"], "Your Kauli dubbing demo",
            mailer.wrap_email_html(inner, title="Your dubbing demo is ready", cta_text="Open your demo", cta_url=link,
                                   base_url=A._site_base(request), signoff="Kauli Team"))
    notice = "Invitation sent" if sent else "Email is not set up here: copy the link and send it yourself"
    return RedirectResponse(f"/staff/demos/{demo_id}?notice={notice}", status_code=303)


@router.post("/staff/demos/{demo_id}/versions")
def make_version(request: Request, demo_id: str, level: str = Form(""), label: str = Form(""),
                 voice: str = Form("")):
    user = _staff(request)
    demo = demos_db.get(demo_id) if user else None
    if not demo:
        return _login()
    if not demo["clip_path"] or level not in demo_orders.LEVELS or len(demo["variants"]) >= MAX_VARIANTS:
        return RedirectResponse(f"/staff/demos/{demo_id}?notice=A+clip+is+needed,+and+at+most+{MAX_VARIANTS}+versions",
                                status_code=303)
    try:
        order_id = demo_orders.create(A, demo, level, user["id"], voice.strip())
    except ValueError as exc:
        return RedirectResponse(f"/staff/demos/{demo_id}?notice={str(exc)[:200]}", status_code=303)
    name = label.strip()[:80] or dubbing_services.LEVEL_BY_KEY[level].name
    variant = {"id": uuid.uuid4().hex[:8], "level": level, "label": name, "order_id": order_id, "sample": "",
               "checks": [], "scores": {}, "comment": ""}
    demos_db.update(demo_id, {"variants": [*demo["variants"], variant]})
    return RedirectResponse(f"/staff/demos/{demo_id}?notice=Version+started", status_code=303)


@router.post("/staff/demos/{demo_id}/versions/{variant_id}")
async def publish(request: Request, demo_id: str, variant_id: str):
    """Save the test list for a version and, when every check is ticked and publishing is asked for, make its sample."""
    if not _staff(request):
        return _login()
    demo = demos_db.get(demo_id)
    variant = next((v for v in demo["variants"] if v["id"] == variant_id), None) if demo else None
    if not variant:
        return _login()
    data = await request.form()
    variant["checks"] = [c for c in data.getlist("checks") if c in CHECKS]
    notice = "Test list saved"
    if data.get("publish"):
        notice = _make_sample(demo, variant)
    demos_db.update(demo_id, {"variants": demo["variants"]})
    return RedirectResponse(f"/staff/demos/{demo_id}?notice={notice}", status_code=303)


def _make_sample(demo: dict, variant: dict) -> str:
    if len(variant["checks"]) < len(CHECKS):
        return "Tick every check before the client sees this version"
    order = db.get_order(variant["order_id"])
    dub = Path(order["outdir"]) / f"dub_{order['target_lang']}.wav" if order else None
    if not dub or not dub.exists():
        return "This version has no dub yet"
    try:
        made = demo_media.sample(demo["clip_path"], str(dub), _folder(demo) / f"sample_{variant['id']}")
    except demo_media.MediaError as exc:
        return str(exc)
    variant["sample"] = made.name
    return "Published to the client"


# ------------------------------------------------------------------------------------------------ the prospect
@router.get("/d/{token}", response_class=HTMLResponse)
def demo_page(request: Request, token: str, problem: str = ""):
    demo = _open_demo(request, token)
    if not demo:
        return _gone()
    return A.templates.TemplateResponse(request, "demo_view.html", {
        "d": demo, "published": [v for v in demo["variants"] if v["sample"]], "scores": SCORES, "problem": problem,
        "languages": A.LANGUAGE_NAMES, "largest": MAX_UPLOAD_BYTES // (1024 * 1024)},
        headers={"X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"})


def _seconds(value: str) -> float:
    """"1:30" or "90" -> seconds; anything else is the beginning."""
    parts = value.strip().split(":")
    if not all(part.isdigit() for part in parts) or len(parts) > 3:
        return 0.0
    total = 0
    for part in parts:
        total = total * 60 + int(part)
    return float(total)


def _back(token: str, problem: str) -> RedirectResponse:
    return RedirectResponse(f"/d/{token}?problem={problem}", status_code=303)


@router.post("/d/{token}/upload")
def upload(request: Request, token: str, full_name: str = Form(""), rights: str = Form(""), start: str = Form("0"),
           recording: Annotated[UploadFile | None, File()] = None):
    demo = _open_demo(request, token)
    if not demo or demo["variants"]:
        return _gone() if not demo else _back(token, "Work on your clip has already started.")
    if not rights or len(full_name.strip()) < 3:
        return _back(token, "Confirm that you have the right to this material and type your name.")
    name = Path((recording.filename if recording else "") or "").name
    if not UPLOADABLE.search(name):
        return _back(token, "Send a video or audio file.")
    folder = _folder(demo)
    raw = folder / f"upload{Path(name).suffix.lower()}"
    try:
        upload_security.stream_save_with_limits(recording, raw, MAX_UPLOAD_BYTES)
        clean, _detail = upload_security.scan_for_malware(str(raw))
        if not clean:
            return _back(token, "That file did not pass the safety scan.")
        clip = demo_media.cut_clip(str(raw), folder, _seconds(start), demo["minutes_limit"] * 60)
    except upload_security.UploadRejected:
        return _back(token, f"The file is over {MAX_UPLOAD_BYTES // (1024 * 1024)} MB. Send a shorter piece.")
    except demo_media.MediaError as exc:
        return _back(token, str(exc))
    finally:
        raw.unlink(missing_ok=True)                       # only the short clip is kept
    demos_db.update(demo["id"], {
        "clip_path": str(clip), "clip_name": name[:200], "rights_name": full_name.strip()[:120],
        "rights_at": time.time(), "rights_ip": rate_limit.client_ip(request)})
    _tell_staff(request, demo, "sent their demo clip")
    return RedirectResponse(f"/d/{token}", status_code=303)


@router.get("/d/{token}/sample/{variant_id}")
def watch(request: Request, token: str, variant_id: str):
    demo = _open_demo(request, token)
    variant = next((v for v in demo["variants"] if v["id"] == variant_id and v["sample"]), None) if demo else None
    path = _folder(demo) / variant["sample"] if variant else None
    if not path or not path.exists():
        return _gone()
    media = "video/mp4" if path.suffix == ".mp4" else "audio/mp4"
    return FileResponse(path, media_type=media, headers={"Content-Disposition": "inline", "Cache-Control": "private"})


@router.post("/d/{token}/score/{variant_id}")
async def score(request: Request, token: str, variant_id: str):
    demo = _open_demo(request, token)
    variant = next((v for v in demo["variants"] if v["id"] == variant_id and v["sample"]), None) if demo else None
    if not variant:
        return _gone()
    data = await request.form()
    variant["scores"] = {key: int(data[key]) for key in SCORES if data.get(key) in ("1", "2", "3", "4", "5")}
    variant["comment"] = str(data.get("comment") or "").strip()[:2000]
    demos_db.update(demo["id"], {"variants": demo["variants"]})
    _tell_staff(request, demo, f"scored the {variant['label']} version")
    return RedirectResponse(f"/d/{token}", status_code=303)


def _draft_quote(demo: dict, variant: dict, minutes: float, episodes: int) -> str:
    item = variant["level"]
    line = {"item": item, "minutes": minutes, "episodes": episodes, "rate": dubbing_services.rate(item),
            "description": f"{demo['source_lang']} to {demo['target_lang']}, as the {variant['label']} sample"}
    return sales_db.create_quote({
        "client_name": demo["client_name"], "client_email": demo["client_email"], "company": demo["company"],
        "title": "Full production after demo", "lines": [line], "valid_days": 30, "rush": 0,
        "setup_fee": dubbing_services.SETUP_FEE_USD if item in dubbing_services.QUOTE_RATES else 0,
        "notes": "", "terms": dubbing_services.DEFAULT_TERMS, "lead_id": demo["lead_id"], "company_id": None},
        demo["created_by"])


@router.post("/d/{token}/approve")
def approve(request: Request, token: str, variant: str = Form(""), full_name: str = Form(""),
            minutes: str = Form(""), episodes: str = Form("1")):
    demo = _open_demo(request, token)
    if not demo or demo["approved_at"]:
        return _gone() if not demo else RedirectResponse(f"/d/{token}", status_code=303)
    chosen = next((v for v in demo["variants"] if v["id"] == variant and v["sample"]), None)
    try:
        length, count = float(minutes), max(1, int(episodes or 1))
    except ValueError:
        length, count = 0.0, 1
    if not chosen or len(full_name.strip()) < 3 or not 0 < length <= 600 or count > 1000:
        return _back(token, "Choose a version, type your name and tell us how long each full video is.")
    quote_id = _draft_quote(demo, chosen, length, count)
    demos_db.update(demo["id"], {"approved_variant": chosen["id"], "approved_name": full_name.strip()[:120],
                                 "approved_at": time.time(), "quote_id": quote_id})
    _tell_staff(request, demo, f"approved the {chosen['label']} version: a draft quote is ready to check and send")
    return RedirectResponse(f"/d/{token}", status_code=303)


# ------------------------------------------------------------------------------------------------ removal
def sweep(now: float | None = None) -> int:
    """Remove the clips, samples and job files of demos past their 30 days. Returns how many were removed."""
    removed = 0
    for demo in demos_db.due_for_removal(now):
        for variant in demo["variants"]:
            order = db.get_order(variant["order_id"])
            if order:
                shutil.rmtree(order["outdir"], ignore_errors=True)
        shutil.rmtree(A.OUTPUT_DIR / "demos" / demo["id"], ignore_errors=True)
        demos_db.update(demo["id"], {"removed_at": time.time(), "clip_path": ""})
        removed += 1
    return removed
