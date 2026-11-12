"""Setting up an order in the background, so nobody has to sit and wait for it.

After a file is uploaded (or a link pasted) the server still has real work to do before an order exists: fetching a
video from a link, pulling the file in, scanning it for viruses and unsafe content, reading its length. For a big file
or a long video that takes minutes, and it used to happen inside the one request the browser was waiting on: close the
tab and nothing told the customer what became of it.

Now that request returns at once with a job number, the same order-creating code runs in a background thread, and the
page follows the job (`GET /account/intakes/<id>`), shows what it is on, and can cancel it. Leaving does no harm: the
job carries on and the order appears in the account. Cancelling is honoured until the point where the order is priced
and money or free minutes would be reserved; after that the order exists and is handled like any other. Nothing here
prices or charges anything: create_order() still does.

Jobs are kept in memory for an hour. If the server restarts mid-way the page is told it lost track of the job (and the
customer is told to look in their orders or send the file again).
"""
from __future__ import annotations

import contextvars
import functools
import logging
import shutil
import threading
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter()
A = None
log = logging.getLogger("kauli.intake")

KEEP_SECONDS = 3600                       # how long a finished job is remembered
STALE_SECONDS = 2 * 3600                  # a job still "working" after this is lost (server restarted, thread died)
_LOCK = threading.Lock()
_JOBS: dict[str, "Intake"] = {}
_SLOTS = threading.BoundedSemaphore(4)    # at most this many are set up at once; the rest wait their turn
_current: contextvars.ContextVar = contextvars.ContextVar("kauli_intake", default=None)


class Cancelled(BaseException):
    """The customer cancelled before the order was priced. Not an Exception, so create_order()'s own `except Exception`
    blocks (a failed download, an unreadable file) let it through instead of reporting a problem with the file."""


class Intake:
    def __init__(self, client_id: str, key: str):
        self.id = uuid.uuid4().hex
        self.client_id, self.key = client_id, key
        self.state, self.step = "working", "waiting"       # working | done | failed | cancelled
        self.url, self.message = "", ""
        self.cancelled, self.committed = False, False
        self.started = self.ended = time.time()
        self.lock = threading.Lock()

    def finish(self, state: str, url: str = "", message: str = "") -> None:
        with self.lock:
            self.state, self.url, self.message, self.ended = state, url, message, time.time()

    def public(self) -> dict:
        return {"state": self.state, "step": self.step, "url": self.url, "message": self.message}


def running() -> bool:
    """True inside a background set-up: the order code then reports a problem by raising it, not by drawing a page."""
    return _current.get() is not None


def _step(name: str) -> None:
    job = _current.get()
    if job is not None:
        job.step = name


def _stop_if_cancelled(folder, point_of_no_return: bool = False) -> None:
    """Called between the slow stages. A cancelled job removes what it brought in and stops; past the last of them it
    can no longer stop."""
    job = _current.get()
    if job is None:
        return
    with job.lock:
        if not job.cancelled:
            job.committed = job.committed or point_of_no_return
            return
    try:
        folder = Path(folder)
        if folder.parent == A.UPLOAD_DIR:                  # only ever an order's own folder
            shutil.rmtree(folder, ignore_errors=True)
    except (TypeError, OSError):
        pass
    raise Cancelled()


def _tracked(fn, name: str, folder_of, last: bool = False):
    """The same function, but a background set-up notes which stage it is on and, after it, whether the customer has
    cancelled."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        _step(name)
        out = fn(*args, **kwargs)
        if _current.get() is not None:
            _stop_if_cancelled(folder_of(args), point_of_no_return=last)
        return out
    return run


def register(app_module) -> None:
    global A
    A = app_module
    # the three slow stages of create_order(), and the folder each one works in
    for attr, step, folder_of, last in (
        ("_download_youtube", "fetch", lambda a: a[1], False),
        ("_resolve_uploaded_audio", "check", lambda a: a[1], False),
        ("probe_duration_minutes", "price", lambda a: Path(a[0]).parent, True),
    ):
        setattr(app_module, attr, _tracked(getattr(app_module, attr), step, folder_of, last))
    app_module.app.include_router(router)


def _sweep() -> None:
    now = time.time()
    for key, job in list(_JOBS.items()):
        if job.state == "working" and now - job.started > STALE_SECONDS:
            job.finish("failed", message="This took too long and was stopped. Please send the file again.")
        if job.state != "working" and now - job.ended > KEEP_SECONDS:
            _JOBS.pop(key, None)


def _accepted(job: Intake) -> JSONResponse:
    return JSONResponse({"intake": job.id}, status_code=202, headers={"Cache-Control": "no-store"})


def defer(request: Request, user, fields: dict):
    """From the top of create_order(): a link or an already-uploaded file, asked for by the order window, is set up in
    the background. Returns the 202 answer carrying the job number, or None to let create_order() carry on in the
    request as it always did (a form posted without the window's header, an attachment that needs this request, the
    API and the meeting bot)."""
    if running() or request.headers.get("x-kauli-intake") != "1" or getattr(request.state, "api_user", None):
        return None
    if not (str(fields.get("upload_key") or "").strip() or str(fields.get("youtube_url") or "").strip()):
        return None
    for name in ("audio", "style_guide"):                 # a file posted with this request is gone when it ends
        if getattr(fields.get(name), "filename", ""):
            return None
    client_id, key = user["client_scope_id"], str(fields.get("idempotency_key") or "").strip()
    with _LOCK:
        _sweep()
        if key:
            for job in _JOBS.values():
                if job.client_id == client_id and job.key == key and job.state == "working":
                    return _accepted(job)                 # pressed twice: the same job, not a second order
        job = Intake(client_id, key)
        _JOBS[job.id] = job
    call = {k: v for k, v in fields.items() if k != "request"}
    threading.Thread(target=_run, args=(job, request, call), daemon=True, name="intake-" + job.id[:6]).start()
    return _accepted(job)


def _run(job: Intake, request: Request, call: dict) -> None:
    with _SLOTS:
        token = _current.set(job)
        try:
            job.step = "fetch"
            response = A.create_order(request, **call)
            where = response.headers.get("location") if response is not None else ""
            if where:
                job.finish("done", url=where)
            else:
                job.finish("failed", message="Your order could not be started.")
        except Cancelled:
            job.finish("cancelled")
        except A.ApiOrderError as exc:                    # a problem the customer is told about, in their own words
            job.finish("failed", message=str(exc))
        except Exception:                                 # noqa: BLE001 - the page must hear that it ended
            log.exception("order set-up failed")
            job.finish("failed", message="Something went wrong setting up your order. Please try again.")
        finally:
            _current.reset(token)


def _mine(request: Request, intake_id: str):
    user = A.current_user(request)
    if not user or user["role"] != "client":
        return None, JSONResponse({"error": "sign in"}, status_code=401)
    job = _JOBS.get(intake_id)
    if job is None or job.client_id != user["client_scope_id"]:
        return None, JSONResponse({"state": "lost"}, status_code=404)
    return job, None


@router.get("/account/intakes/{intake_id}")
def intake_status(request: Request, intake_id: str):
    job, problem = _mine(request, intake_id)
    return problem or JSONResponse(job.public(), headers={"Cache-Control": "no-store"})


@router.post("/account/intakes/{intake_id}/cancel")
def intake_cancel(request: Request, intake_id: str):
    """Stops the set-up if it has not reached pricing yet. `cancelled: false` means it is past that and the order
    exists or is about to."""
    job, problem = _mine(request, intake_id)
    if problem:
        return problem
    with job.lock:
        if job.state == "working" and not job.committed:
            job.cancelled = True
            job.state = "cancelled"
            job.ended = time.time()
    answer = {"cancelled": job.state == "cancelled", "state": job.state}
    return JSONResponse(answer, headers={"Cache-Control": "no-store"})
