"""The free try-it box on the home page: send a file or a video link with no account, see a short part of the result,
and open the whole thing in a free account.

What a visitor can try: a transcript, a translation, or subtitles (the same transcript in the language chosen). Dubbing
needs an account, and the box says so before anything is uploaded.

Nothing is accepted before it has been checked. Choosing a file (or pasting a link) first goes to /try/precheck:
  - today's free tries must be left (this address has three a day, the site a fixed number);
  - a file: its name must be an allowed audio or video type, its size within the limit, and its first bytes must be
    those of a real audio or video container (the same signature check every upload gets);
  - a link: its host must be one of the video sites we fetch, and the site must be reachable from here.
Only then does the server hand out a signed, single-use, one-hour pass. /try/start and /try/link refuse any request
without one before a single byte of the body is read (guest_gate), and the pass fixes the size and the link, so a
different file cannot be swapped in. The upload then goes through the full pipeline every order gets (ffprobe, malware
scan, content-safety scan, metadata strip) inside create_order.

The visitor can cancel at any moment. Cancelling before the file arrives stops the upload and nothing is kept;
cancelling after (or from the result page) removes the order, its files and the guest account (guest_cleanup), and says
nothing about it. A try only counts against the three a day when it worked, so a rejected file uses none.
"""
from __future__ import annotations

import base64
import binascii
import math
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from starlette.datastructures import UploadFile as _Upload

from . import db, guest_cleanup, guest_limits, rate_limit, upload_security, video_links

router = APIRouter()
A = None
SERVICES = ("transcribe", "translate", "subtitles")
SIGNUP = "/login?mode=signup"
FORMATS = "an MP3, WAV, M4A or MP4 file"
PASS_AGE_S = 3600                          # a pass is good for an hour: time enough to upload a large file slowly
BODY_OVERHEAD = 1024 * 1024                # the form around the file
MAX_LINK_MINUTES = 180                     # longer videos are refused before anything is downloaded
PREVIEW_SHARE = 0.30                       # a guest sees the first 30% of the transcript, the rest is in the account
_LOCK = threading.Lock()
_TRIES: dict = {}                          # pass id -> {"used", "cancelled", "order", "guest", "at"}


def register(app_module) -> None:
    global A
    A = app_module
    guest_cleanup.register(app_module)
    guest_limits.register(app_module)
    app_module.app.include_router(router)
    app_module.app.middleware("http")(guest_gate)
    app_module.templates.env.globals["guest_options"] = options


# --------------------------------------------------------------------------------------------- what is offered
def sources() -> dict:
    """The languages a visitor can say are spoken: all but the ones a person has to transcribe by hand."""
    return {c: n for c, n in A.LANGUAGE_NAMES.items() if c not in A.MANUAL_TRANSCRIPTION_LANGUAGES}


def targets() -> dict:
    """The languages a visitor can translate into: English and Swahili, and the wider languages when Instant AI
    translation is switched on."""
    codes = ["en", "sw"] + (sorted(A.AI_ONLY_LANGUAGES) if A._lara_configured() else [])
    return {c: A.LANGUAGE_NAMES[c] for c in codes if c in A.LANGUAGE_NAMES and c != "ki"}


def _english_first(names: dict) -> dict:
    return dict(sorted(names.items(), key=lambda kv: (kv[0] != "en", kv[1])))


def options(request) -> dict:
    """For the template: the two language lists (names sorted, English first) and the language to preselect."""
    country = (request.headers.get("cf-ipcountry") or "").upper()
    return {"sources": _english_first(sources()), "targets": _english_first(targets()),
            "default": "sw" if country == "KE" else "en"}


# ------------------------------------------------------------------------------------------------ availability
def closed_message(request) -> str | None:
    """Why a free try cannot start now (this address, network or device used its tries, or the day's total is used)."""
    return guest_limits.closed_message(request, guest_limits.device_of(request), A.GUEST_TRIALS_PER_DAY)


BUSY = "Lots of people are trying Kauli right now. Please try again in a few minutes."


@router.get("/try/availability")
def availability(request: Request):
    message = closed_message(request)
    return JSONResponse({"open": message is None, "message": message, "signup": SIGNUP},
                        headers={"Cache-Control": "no-store"})


def _fail(message: str, status: int = 400, signup: bool = False) -> JSONResponse:
    body = {"error": message}
    if signup:
        body["signup"] = SIGNUP
    return JSONResponse(body, status_code=status)


# ----------------------------------------------------------------------------------------------------- the pass
def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(A._session_secret, salt="guest-try")


def _prune(now: float) -> None:
    for key in [k for k, v in _TRIES.items() if now - v["at"] > 2 * PASS_AGE_S]:
        _TRIES.pop(key, None)


def issue(kind: str, **fields) -> str:
    tid = secrets.token_hex(8)
    with _LOCK:
        _prune(time.time())
        _TRIES[tid] = {"used": False, "cancelled": False, "order": None, "guest": None, "at": time.time()}
    return _serializer().dumps({"tid": tid, "kind": kind, **fields})


def read(token: str | None) -> dict | None:
    """The pass's contents when it is genuine, fresh and not yet used or cancelled, otherwise None."""
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=PASS_AGE_S)
    except BadSignature:
        return None
    state = _TRIES.get(data.get("tid"))
    if not state or state["used"] or state["cancelled"]:
        return None
    return data


def _use(tid: str) -> bool:
    with _LOCK:
        state = _TRIES.get(tid)
        if not state or state["used"] or state["cancelled"]:
            return False
        state["used"] = True
        return True


def _cancelled(tid: str) -> bool:
    return bool((_TRIES.get(tid) or {}).get("cancelled"))


def _cancel(tid: str) -> None:
    """Mark the try cancelled; if its order already exists, remove it now. Otherwise the running request notices at
    its next step and removes what it made."""
    with _LOCK:
        state = _TRIES.get(tid)
        if not state:
            return
        state["cancelled"] = True
        guest = state["guest"]
    if guest:
        guest_cleanup.discard(guest)


async def guest_gate(request: Request, call_next):
    """Before the body of an upload or a link request is read: it must carry a genuine pass, and a file's size must
    be the one that was checked."""
    if request.method == "POST" and request.url.path in ("/try/start", "/try/link"):
        data = read(request.headers.get("x-try-token"))
        wanted = "file" if request.url.path == "/try/start" else "link"
        if not data or data.get("kind") != wanted:
            return _fail("That upload was not checked yet. Please choose your file again.", 400)
        if data.get("dev") != guest_limits.device_of(request):
            return _fail("Please turn on cookies for this site, then choose your file again.", 400)
        length = request.headers.get("content-length") or "0"
        if wanted == "file" and length.isdigit() and int(length) > int(data.get("size", 0)) + BODY_OVERHEAD:
            return _fail("That file is bigger than the one that was checked. Please choose it again.", 413)
    return await call_next(request)


# ------------------------------------------------------------------------------------------------ the checks
def _head(value) -> bytes | None:
    try:
        raw = base64.b64decode(str(value or ""), validate=True)
    except (binascii.Error, ValueError):
        return None
    return raw if 0 < len(raw) <= 4096 else None


def _check_file(body: dict) -> str | None:
    """The reason a file may not be sent (its name, size and first bytes are looked at), or None."""
    name, size = str(body.get("name") or ""), body.get("size")
    if not isinstance(size, int) or size <= 0:
        return "That file is empty. Choose another one."
    if size > A.GUEST_TRIAL_MAX_BYTES:
        return "That file is over 95 MB. Create a free account to upload larger files."
    try:
        upload_security.safe_stored_filename(name, upload_security.ALLOWED_MEDIA_EXTENSIONS)
    except upload_security.UploadRejected:
        return "That file type is not supported. Try an MP3, WAV, M4A, MP4 or MOV file."
    head = _head(body.get("head"))
    if head is None or upload_security.sniff_container(head) is None:
        return "That does not look like a real audio or video file. Try " + FORMATS + "."
    return None


def _check_link(url: str) -> str | None:
    site = video_links.site_for(url)
    if not site:
        return video_links.UNSUPPORTED
    if site == "YouTube" and video_links.youtube_mode() == "browser":
        return (video_links.BROWSER_ONLY + " Download the video and upload the file here instead, "
                "or record it in your free account.")
    return None


@router.post("/try/precheck")
async def precheck(request: Request):
    """Everything that can be checked before a byte of the file is sent. Returns the pass for the upload."""
    ok, _ = rate_limit.check(f"guest-precheck:{rate_limit.client_ip(request)}", 40, 600)
    if not ok:
        return _fail("That is a lot of attempts. Please wait a few minutes.", 429, True)
    if guest_limits.looks_automated(request):
        return _fail("This free try is for people using a web browser. Create a free account to use Kauli from code.",
                     403, True)
    try:
        body = await request.json()
    except ValueError:
        return _fail("That request could not be read. Please try again.")
    message = closed_message(request)
    if message:
        return _fail(message, 429, True)
    if guest_limits.busy():
        return _fail(BUSY, 503)
    device = guest_limits.device_of(request)
    fresh = None if device else guest_limits.new_device()
    device = device or fresh[0]
    result = _pass_for(body, device)
    if fresh and result.status_code == 200:
        result.set_cookie(guest_limits.COOKIE, fresh[1], max_age=guest_limits.COOKIE_AGE_S, httponly=True,
                          samesite="lax")
    return result


def _pass_for(body: dict, device: str) -> JSONResponse:
    """The pass for a file or link that passed its checks, or the reason it did not. The languages are checked too, so
    a choice the server would refuse is never found out after the upload."""
    _, _, error = _languages(str(body.get("source_lang") or "en"), str(body.get("target_lang") or ""),
                             str(body.get("service") or "transcribe"))
    if error:
        return _fail(error)
    if body.get("kind") == "link":
        url = str(body.get("url") or "").strip()[:500]
        problem = _check_link(url)
        return _fail(problem) if problem else JSONResponse({"token": issue("link", dev=device, url=url)})
    problem = _check_file(body)
    if problem:
        return _fail(problem, 413 if "95 MB" in problem else 400, "95 MB" in problem)
    return JSONResponse({"token": issue("file", dev=device, size=body["size"])})


# ------------------------------------------------------------------------------------------------------ the try
def _languages(source: str, target: str, service: str) -> tuple[str, str, str | None]:
    """(source, target, error): what to order, or why not. A translation needs a different language to go into."""
    if source not in sources():
        return source, source, "Choose the language spoken in the recording."
    same = target in ("", "same", source)
    if service == "translate" and same:
        return source, source, "Choose the language to translate into."
    if same:
        return source, source, None
    if target not in targets():
        return source, source, "We cannot translate into that language yet. Choose another, or create a free account."
    if source not in ("en", "sw") and not A._lara_configured():
        return source, source, "Translating from that language is not available yet. Try a transcript instead."
    if A._pick_mt(source, target, "local", "ai")[1]:
        return source, source, "We cannot translate between those two languages in the free try yet. Choose another."
    return source, target, None


def _is_guest(user) -> bool:
    try:
        return bool(user["is_guest"])
    except (KeyError, IndexError):
        return False


def _save(audio: UploadFile, folder: Path, declared: int) -> tuple[Path | None, JSONResponse | None]:
    src = folder / Path(audio.filename or "recording").name
    size = 0
    with open(src, "wb") as out:
        while chunk := audio.file.read(1 << 20):
            size += len(chunk)
            if size > min(A.GUEST_TRIAL_MAX_BYTES, declared):
                return None, _fail("That file is bigger than the one that was checked. Please choose it again.", 413)
            out.write(chunk)
    return (src, None) if size else (None, _fail("That file is empty. Choose another one."))


def _trim(src: Path, folder: Path, minutes: float) -> tuple[Path, bool]:
    """The recording itself, or its first free minutes when it is longer. Raises if it cannot be cut."""
    if minutes <= A.GUEST_TRIAL_MAX_MINUTES:
        return src, False
    final = folder / "free-minutes.mp3"
    subprocess.run(["ffmpeg", "-y", "-i", str(src), "-vn", "-t", str(int(A.GUEST_TRIAL_MAX_MINUTES * 60)), "-ac", "1",
                    "-ar", "16000", "-b:a", "64k", str(final)], capture_output=True, timeout=120, check=True)
    return final, True


def _order(request: Request, tid: str, final: Path, source: str, target: str):
    """Create the order as a new guest. Returns (order link, None, guest id) or (None, the reason, None)."""
    guest_id = db.create_guest_user()
    with _LOCK:
        _TRIES[tid]["guest"] = guest_id
    guest = dict(db.get_user(guest_id))
    guest["client_scope_id"] = guest_id
    request.state.api_user = guest
    service = "translate" if target != source else "transcribe"
    with open(final, "rb") as fh:
        upload = _Upload(file=fh, filename=final.name)
        try:
            resp = A.create_order(
                request, audio=upload, upload_key="", youtube_url="", source_lang=source, target_lang=target,
                service_level=service, addon_video_deliverables="", addon_human_voice_over="", addon_premium_voice="",
                premium_voice_id="", addon_audio_cleanup="", instr_speaker_ids="", instr_verbatim_level="clean_read",
                instr_transcribe_lyrics="", instr_use_italics="", instr_existing_subs="ignore", instr_no_audio="tag",
                instr_wrong_language="tag", instr_instrumental_only="tag", instr_notes="", style_guide=None,
                idempotency_key="", folder_name="", voice_clone_consent="", rush="", review_tier="ai")
        except A.ApiOrderError as exc:
            guest_cleanup.discard(guest_id)
            return None, str(exc), None
    loc = resp.headers.get("location", "") if isinstance(resp, RedirectResponse) else ""
    if re.match(r"^/account/orders/[0-9a-f]+$", loc):
        return loc, None, guest_id
    guest_cleanup.discard(guest_id)
    why = (getattr(resp, "context", None) or {}).get("error")
    return None, why or "We could not start that one. Create a free account to try again.", None


def _finish(request: Request, data: dict, final: Path, source: str, target: str):
    """From a checked recording to an order, stopping (and removing what was made) if the visitor cancelled."""
    tid = data["tid"]
    if _cancelled(tid):
        return JSONResponse({"cancelled": True})
    link_, why, guest_id = _order(request, tid, final, source, target)
    if not link_:
        return _fail(why, 400, True)
    guest_limits.record(request, data["dev"])             # counted the moment the order exists, cancelled or not
    if _cancelled(tid):
        guest_cleanup.discard(guest_id)
        return JSONResponse({"cancelled": True})
    A.sessions.sign_in(request, guest_id)
    return JSONResponse({"redirect": link_})


def _prepare(src: Path, folder: Path, tid: str):
    """(final file, trimmed, minutes) or a JSON response. Reads the length and cuts it to the free minutes."""
    try:
        minutes = A.probe_duration_minutes(str(src))
    except Exception:  # noqa: BLE001
        return _fail(f"We could not read that recording. Try {FORMATS}.")
    if _cancelled(tid):
        return JSONResponse({"cancelled": True})
    try:
        final, trimmed = _trim(src, folder, minutes)
    except Exception:  # noqa: BLE001
        return _fail(f"We could not prepare that recording. Try {FORMATS}.")
    return final, trimmed, minutes


def _guarded(work):
    """Run `work(folder)` in a temporary folder that is always removed, turning any failure into a clear sentence."""
    folder = Path(tempfile.mkdtemp(prefix="guest-"))
    try:
        return work(folder)
    except Exception as exc:  # noqa: BLE001 - whatever goes wrong, the visitor gets a clear sentence and a way forward
        A.api_log.warning("guest try failed", extra={"error": f"{type(exc).__name__}: {exc}"})
        return _fail("We could not finish that just now, and nothing was charged. Please try again in a minute, "
                     "or create a free account.", 500, True)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _begin(request: Request, source_lang: str, target_lang: str, service: str):
    """(pass data, source, target) or a JSON response saying why not."""
    user = A.current_user(request)
    if user and not _is_guest(user):
        return JSONResponse({"redirect": "/account#new-project"})
    message = closed_message(request)
    if message:
        return _fail(message, 429, True)
    if guest_limits.busy():
        return _fail(BUSY, 503)
    source, target, error = _languages(source_lang, target_lang, service if service in SERVICES else "transcribe")
    if error:
        return _fail(error)
    data = read(request.headers.get("x-try-token"))
    if not data or not _use(data["tid"]):
        return _fail("That upload was not checked yet. Please choose your file again.")
    return data, source, target


@router.post("/try/start")
def start(request: Request, audio: Annotated[UploadFile, File()], source_lang: Annotated[str, Form()] = "en",
          target_lang: Annotated[str, Form()] = "", service: Annotated[str, Form()] = "transcribe"):
    """A checked file: up to the free minutes (30) of it are processed. The visitor then sees a short part of the
    result (the guest page) and the whole of it inside a free account."""
    begun = _begin(request, source_lang, target_lang, service)
    if isinstance(begun, JSONResponse):
        return begun
    data, source, target = begun

    def work(folder: Path):
        src, problem = _save(audio, folder, int(data.get("size", 0)))
        if problem:
            return problem
        prepared = _prepare(src, folder, data["tid"])
        return prepared if isinstance(prepared, JSONResponse) else _finish(request, data, prepared[0], source, target)
    return _guarded(work)


def _fetch(url: str, folder: Path) -> tuple[Path, str] | JSONResponse:
    """Download the audio of a checked video link, refusing a video that is too long before downloading it."""
    try:
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True,
                **A.YT_DLP_EXTRACTOR_ARGS, **A._youtube_extra_opts()}
        with A.yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        if (info.get("duration") or 0) > MAX_LINK_MINUTES * 60:
            return _fail("That video is too long to try here. Create a free account to use longer videos.", 400, True)
        path, display, _video_id = A._download_youtube(url, folder)
    except Exception as exc:  # noqa: BLE001 - said in plain words, never the downloader's own text
        return _fail(video_links.explain(exc, url))
    return path, display


@router.post("/try/link")
def link(request: Request, source_lang: Annotated[str, Form()] = "en", target_lang: Annotated[str, Form()] = "",
         service: Annotated[str, Form()] = "transcribe"):
    """A checked video link: its audio is fetched, then handled exactly like an uploaded file."""
    begun = _begin(request, source_lang, target_lang, service)
    if isinstance(begun, JSONResponse):
        return begun
    data, source, target = begun

    def work(folder: Path):
        fetched = _fetch(data["url"], folder)
        if isinstance(fetched, JSONResponse):
            return fetched
        prepared = _prepare(fetched[0], folder, data["tid"])
        return prepared if isinstance(prepared, JSONResponse) else _finish(request, data, prepared[0], source, target)
    return _guarded(work)


# --------------------------------------------------------------------------------------------------- cancelling
@router.post("/try/cancel")
async def cancel(request: Request):
    """Cancel a try, silently. With a pass: the upload or link in progress. From the result page: the guest's own
    order. Either way everything made for it is removed and nothing is shown to the visitor."""
    try:
        body = await request.json()
    except ValueError:
        body = {}
    token = str(body.get("token") or request.headers.get("x-try-token") or "")
    try:
        data = _serializer().loads(token, max_age=2 * PASS_AGE_S) if token else None
    except BadSignature:
        data = None
    if data:
        _cancel(data["tid"])
    user = A.current_user(request)
    if user and _is_guest(user) and (body.get("order") or not data):
        guest_cleanup.discard(user["id"])
        A.sessions.sign_out(request)
    return Response(status_code=204)


# ------------------------------------------------------------------------------------------- the short preview
def _seconds(ms) -> str:
    total = int((ms or 0) // 1000)
    return f"{total // 60}:{total % 60:02d}"


def preview(order) -> list[dict]:
    """The first 30% of the transcript (or translation) for the guest page: only these lines are ever sent to the
    page, so the rest is not in it to be found. At least one line when there is any speech."""
    job = A._load_job(order)
    if job is None:
        return []
    lines = []
    for seg in job.segments:
        if getattr(seg, "segment_type", "speech") != "speech":
            continue
        pick = (seg.final_text, seg.source_final_text) if order["service_level"] == "translate" \
            else (seg.source_final_text, seg.final_text)
        text = next((t.strip() for t in pick if t and t.strip()), "")
        if text:
            lines.append({"time": _seconds(getattr(seg, "start_ms", 0)), "text": text})
    return lines[:max(1, math.ceil(len(lines) * PREVIEW_SHARE))] if lines else []


def page(request: Request, user, order, error: str | None, notice: str | None):
    """What a guest sees for their order: progress, then the first 30% and a button for the whole result."""
    ready = order["status"] in ("ready_for_delivery", "delivered")
    return A.templates.TemplateResponse(request, "guest_order.html", {
        "user": user, "order": order, "ready": ready, "failed": order["status"] in ("failed", "dead_letter"),
        "error": error, "notice": notice, "max_minutes": int(A.GUEST_TRIAL_MAX_MINUTES), "guest_page": True,
        "minutes": round(order["duration_minutes"] or 0.0, 1), "preview": preview(order) if ready else []})


def claim(request: Request, email: str, user_id: str) -> None:
    """On any sign-in or sign-up: a try made in this browser becomes the account's (whichever way they signed in)."""
    guest_id = request.session.get("user_id")
    if guest_id and guest_id != user_id:
        row = db.get_user(guest_id)
        if row and _is_guest(row):
            db.add_guest_claim(email, guest_id)
    db.claim_guest_orders(email, user_id)
