"""Staff > Resources > Media library: every video and audio piece Kauli has made, in one place, each with all of its
separate audio (the full mix, the voice on its own, the music, the effects, music and effects together, and every
language version), to play, download, and send through our own pipeline to fix.

Where the pieces come from:
    made by us      webapp/data/media_library/<slug>/ and its library.json, written by scripts/export_media_library.py
                    (promos, walkthroughs, podcast episodes, demo scenes)
    on the website  the demo recordings and videos in webapp/static/demo/, one item per demo with its languages
    guide audio     the spoken guides in the data folder's blog_audio/

"Send to the pipeline" makes an ordinary job owned by the staff member (folder "Media library"): a transcript, a
translation or a dub at the level chosen, through the same steps and editors as paid work, costing nothing. A fixed
version can then be added back to the item with "Add a file"; nothing is ever overwritten. Files are reached by their
place in an item's list, never by a path from the address, so nothing outside these folders can be served.
"""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from . import blog_audio, db, demo_orders, upload_security, worker

router = APIRouter(prefix="/staff/resources/media")
A = None
DEMO_DIR = Path(__file__).parent / "static" / "demo"
BRAND_DIR = Path(__file__).parent / "static" / "brand"          # made by scripts/make_brand_sting.py
TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mp3": "audio/mpeg",
         ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac", ".flac": "audio/flac", ".ogg": "audio/ogg",
         ".srt": "text/plain", ".vtt": "text/vtt", ".jpg": "image/jpeg", ".png": "image/png", ".zip": "application/zip"}
PLAYABLE = {".mp4", ".mov", ".webm", ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
SERVICES = {"transcribe": "Transcript", "translate": "Translation", "dub": "Dub"}
LEVEL_NAMES = {"instant": "Instant AI", "reviewed": "Reviewed", "professional": "Professional", "studio": "Studio"}
DEMOS = {"video": "Product video", "call": "Support call", "course": "Lesson", "field": "Field recording",
         "interview": "Interview", "meeting": "Meeting", "news": "News segment", "podcast": "Podcast"}
LANGS = {"en": "English", "es": "Spanish", "sw": "Swahili", "de": "German", "zh": "Mandarin", "ki": "Kikuyu",
         "fr": "French"}
EXTRA_TYPES = {".srt", ".vtt", ".jpg", ".png", ".zip"}
_lock = threading.Lock()


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)
    app_module.templates.env.globals["media_library_count"] = lambda: len(items())


def lib_dir() -> Path:
    return db.DB_PATH.parent / "media_library"


def _manifest() -> dict:
    path = lib_dir() / "library.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"items": []}


def _save(data: dict) -> None:
    path = lib_dir() / "library.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------------------------------------------ the items
def _file(path: Path, label: str, role: str, **extra) -> dict | None:
    if not path.is_file() or path.suffix.lower() not in TYPES:
        return None
    return {"path": path, "label": label, "role": role, "ext": path.suffix.lower(),
            "size": f"{path.stat().st_size / 1_048_576:.1f} MB", "playable": path.suffix.lower() in PLAYABLE, **extra}


def _made_by_us(data: dict) -> list[dict]:
    out = []
    for it in data.get("items", []):
        folder = lib_dir() / it["slug"]
        files = [f for f in (_file(folder / e["file"], e["label"], e["role"]) for e in it["files"]) if f]
        out.append({**{k: it[k] for k in ("slug", "title", "group", "kind", "about")}, "files": files})
    return out


def _site_demos() -> list[dict]:
    out = []
    for key, title in DEMOS.items():
        files = [_file(DEMO_DIR / f"src-{key}.mp3", "Original recording", "mix"),
                 _file(DEMO_DIR / f"{key}-demo.mp4", "Video on its page", "video")]
        for code, lang in LANGS.items():
            files += [_file(DEMO_DIR / f"vid-{key}-{code}.mp4", f"{lang} video", f"video-{code}"),
                      _file(DEMO_DIR / f"in-{key}-{code}.mp3", f"{lang} version", f"version-{code}"),
                      _file(DEMO_DIR / f"dub-{key}-{code}.mp3", f"{lang} dub", f"version-{code}")]
        files = [f for f in files if f]
        if files:
            kind = "video" if any(f["ext"] == ".mp4" for f in files) else "audio"
            out.append({"slug": f"site-{key}", "title": f"{title} demo", "group": "Website demos", "kind": kind,
                        "about": "The try-it demo on the website, in every language it plays.", "files": files})
    return out


def _brand() -> list[dict]:
    """The animated logo with Kauli's sound, to put at the end of every video, in each shape the platforms want."""
    files = [_file(BRAND_DIR / "kauli-logo-sting-16x9.mp4", "Wide 16:9 (YouTube, website)", "video"),
             _file(BRAND_DIR / "kauli-logo-sting-9x16.mp4", "Vertical 9:16 (Reels, TikTok, Shorts)", "video-vertical"),
             _file(BRAND_DIR / "kauli-logo-sting-1x1.mp4", "Square 1:1 (feeds)", "video-square"),
             _file(BRAND_DIR / "kauli-sonic-logo.mp3", "Sound only, 3 s (podcasts, audio)", "mix"),
             _file(BRAND_DIR / "kauli-chime.mp3", "Short chime, 2 s", "mix"),
             _file(BRAND_DIR / "kauli-logo-poster.png", "Still", "thumbnail")]
    files = [f for f in files if f]
    if not files:
        return []
    return [{"slug": "brand-end-card", "title": "Logo end card", "group": "Brand", "kind": "video",
             "about": "Add it to the end of every video. 4 seconds, with the Kauli sound.", "files": files}]


def _guide_audio() -> list[dict]:
    files = [_file(p, p.stem.replace("-", " ").capitalize(), "mix") for p in sorted(blog_audio.audio_dir().glob("*"))]
    files = [f for f in files if f]
    return [{"slug": "guide-audio", "title": "Spoken guides", "group": "Guide audio", "kind": "audio",
             "about": "The audio versions of the written guides.", "files": files}] if files else []


def items() -> list[dict]:
    """Every item, with the files staff added to it last."""
    data = _manifest()
    out = _brand() + _made_by_us(data) + _site_demos() + _guide_audio()      # the end card first: every video uses it
    added, jobs = data.get("added", {}), data.get("jobs", {})
    for it in out:
        for e in added.get(it["slug"], []):
            f = _file(lib_dir() / it["slug"] / "added" / e["file"], e["label"], "added", note=e.get("note", ""))
            if f:
                it["files"].append(f)
        it["jobs"] = jobs.get(it["slug"], [])
        it["main"] = next((f for f in it["files"] if f["ext"] == ".mp4"), None) or \
            next((f for f in it["files"] if f["playable"]), None)
    return out


def _find(slug: str, index: int) -> tuple[dict | None, dict | None]:
    it = next((i for i in items() if i["slug"] == slug), None)
    if not it or not 0 <= index < len(it["files"]):
        return it, None
    return it, it["files"][index]


# ------------------------------------------------------------------------------------------------ the pipeline
def start_job(path: Path, name: str, service: str, source: str, target: str, level: str, staff_id: str) -> str:
    """An ordinary job on a copy of the file, owned by staff. Raises ValueError with a plain reason."""
    review, premium = demo_orders.LEVELS[level]
    target = source if service == "transcribe" else target
    if service != "transcribe" and target == source:
        raise ValueError("Choose a different language to translate or dub into.")
    if source in A.MANUAL_TRANSCRIPTION_LANGUAGES and review == "ai":
        raise ValueError("This language is typed by a person, so choose a reviewed level.")
    minutes = A.probe_duration_minutes(str(path))
    mt = tts = "stub"
    if service != "transcribe":
        mt, problem = A._pick_mt(source, target, "claude", review, minutes=minutes)
        if problem:
            raise ValueError(problem)
    if service == "dub":
        tts = demo_orders._voice_provider(A, source, target, premium)
    order_id = uuid.uuid4().hex[:10]
    (A.UPLOAD_DIR / order_id).mkdir(parents=True, exist_ok=True)
    copy = A.UPLOAD_DIR / order_id / f"source{path.suffix.lower()}"
    shutil.copyfile(path, copy)
    outdir = A.OUTPUT_DIR / order_id
    outdir.mkdir(parents=True, exist_ok=True)
    asr = A._route_asr("transkriptor", source_lang=source, free_covered=False)
    db.create_order(order_id, staff_id, name + path.suffix.lower(), str(copy), source, target, "enterprise", asr, mt,
                    tts, str(outdir), folder_name="Media library")
    db.set_order_billing(order_id, service, minutes, 0.0, addons=[], cost_breakdown={}, is_rush=False,
                         review_tier=review, billing_market="intl")
    worker.submit_job(order_id)
    return order_id


def _remember_job(slug: str, order_id: str, what: str) -> None:
    with _lock:
        data = _manifest()
        data.setdefault("jobs", {}).setdefault(slug, []).insert(0, {"id": order_id, "what": what, "at": time.time()})
        _save(data)


def _job_rows(it: dict) -> list[dict]:
    rows = []
    for j in it["jobs"][:8]:
        order = db.get_order(j["id"])
        if order:
            rows.append({"id": j["id"], "what": j["what"], "status": (order["status"] or "").replace("_", " ")})
    return rows


# ------------------------------------------------------------------------------------------------ routes
def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


@router.get("", response_class=HTMLResponse)
def library(request: Request):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    its = items()
    for it in its:
        it["job_rows"] = _job_rows(it)
    groups = list(dict.fromkeys(it["group"] for it in its))
    return A.templates.TemplateResponse(request, "staff_media_library.html", {
        "user": user, "theme": "dark", "items": its, "groups": groups, "services": SERVICES,
        "levels": LEVEL_NAMES, "languages": A.LANGUAGE_NAMES, "error": request.query_params.get("error", ""),
        "started": request.query_params.get("started", "")})


@router.get("/{slug}/{index}")
def media_file(request: Request, slug: str, index: int, download: str = ""):
    if not _staff(request):
        return RedirectResponse("/login", status_code=303)
    it, f = _find(slug, index)
    if not f:
        return HTMLResponse("Not found.", status_code=404)
    if download:
        return FileResponse(f["path"], media_type=TYPES[f["ext"]], filename=f"{it['slug']}-{f['path'].name}")
    return FileResponse(f["path"], media_type=TYPES[f["ext"]], content_disposition_type="inline",
                        headers={"Cache-Control": "private, max-age=600"})


@router.post("/{slug}/pipeline")
def send_to_pipeline(request: Request, slug: str, file_index: int = Form(...), service: str = Form("transcribe"),
                     source_lang: str = Form("en"), target_lang: str = Form("es"), level: str = Form("reviewed")):
    user = _staff(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    it, f = _find(slug, file_index)
    langs = A.LANGUAGE_NAMES
    if (not f or not f["playable"] or service not in SERVICES or level not in LEVEL_NAMES
            or source_lang not in langs or target_lang not in langs):
        return RedirectResponse(f"/staff/resources/media?error=Choose+a+file,+a+job+and+the+languages#{slug}", 303)
    what = f"{SERVICES[service]}, {LEVEL_NAMES[level]}: {f['label']}"
    try:
        order_id = start_job(f["path"], f"{it['title']} - {f['label']}", service, source_lang, target_lang, level,
                             user["id"])
    except ValueError as exc:
        return RedirectResponse(f"/staff/resources/media?error={_q(str(exc))}#{slug}", status_code=303)
    _remember_job(slug, order_id, what)
    return RedirectResponse(f"/staff/resources/media?started={order_id}#{slug}", status_code=303)


@router.post("/{slug}/add")
def add_file(request: Request, slug: str, file: Annotated[UploadFile, File()], label: str = Form("")):
    """A fixed version or a new piece, kept next to the others (nothing is replaced)."""
    user = _staff(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not any(i["slug"] == slug for i in items()) or not file.filename:
        return RedirectResponse(f"/staff/resources/media?error=Choose+a+file#{slug}", status_code=303)
    folder = lib_dir() / slug / "added"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / file.filename
    try:
        if Path(file.filename).suffix.lower() in EXTRA_TYPES:
            audit = upload_security.validate_generic_upload(file, dest, file.filename, EXTRA_TYPES)
        else:
            audit = upload_security.validate_media_upload(file, dest, file.filename)
    except upload_security.UploadRejected as exc:
        return RedirectResponse(f"/staff/resources/media?error={_q(str(exc))}#{slug}", status_code=303)
    stored = Path(audit["final_path"]).name
    with _lock:
        data = _manifest()
        data.setdefault("added", {}).setdefault(slug, []).append(
            {"file": stored, "label": (label.strip() or Path(file.filename).stem)[:80],
             "note": f"Added by {user['display_name'] or user['email']} on {time.strftime('%d %b %Y')}"})
        _save(data)
    return RedirectResponse(f"/staff/resources/media#{slug}", status_code=303)


def _q(text: str) -> str:
    from urllib.parse import quote_plus
    return quote_plus(text[:200])
