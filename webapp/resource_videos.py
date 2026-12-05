"""Kauli's own videos, kept on this server rather than on YouTube: a walk-through for every customer, one for studios
and production houses, and the promos.

Customers watch them under Resources while signed in. The player has no download button and there is no download
link (a determined viewer can still record a screen; this keeps the files from being passed around casually). Staff
download every file from Staff > Resources.

The files live in the private data volume (webapp/data/resource_videos/), not in the repository, and are uploaded
to the server when they change. Only the names listed in VIDEOS are ever served, so no path from the address can
reach any other file.
"""
from __future__ import annotations

import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from . import db

router = APIRouter()
A = None
VIDEO_DIR = Path(__file__).parent / "data" / "resource_videos"

# slug: who may watch it ("clients", "enterprise" or "staff"), file stem, title, what it shows
VIDEOS = {
    "getting-started": ("clients", "kauli-getting-started", "Getting started with Kauli",
                        "Your home, placing an order, your transcript, downloads, dubbing, billing and help."),
    "studios": ("enterprise", "kauli-for-studios", "Kauli for studios and production houses",
                "Dubbing levels, asking for a quote, approving it, your project page and delivery."),
    "promo-dubbing": ("staff", "kauli-dubbing-promo", "Dubbing promo (YouTube)", "For YouTube and social posts."),
    "promo-translation": ("staff", "kauli-translation-promo", "Translation promo (YouTube)",
                          "For YouTube and social posts."),
}
KINDS = {"mp4": ("video/mp4", "Video"), "jpg": ("image/jpeg", "Thumbnail"), "srt": ("text/plain", "Captions")}
FILE_KINDS = {"mp4": "", "jpg": "-thumbnail", "srt": ""}      # the thumbnail is <stem>-thumbnail.jpg


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)
    app_module.templates.env.globals["staff_videos"] = staff_list


def _path(slug: str, kind: str) -> Path | None:
    if slug not in VIDEOS or kind not in KINDS:
        return None
    path = VIDEO_DIR / f"{VIDEOS[slug][1]}{FILE_KINDS[kind]}.{kind}"
    return path if path.is_file() else None


def is_enterprise(user) -> bool:
    """A studio or company customer: the Enterprise plan, or a dubbing quote sent to them or accepted."""
    try:
        scope = user["client_scope_id"] if "client_scope_id" in dict(user) else user["id"]
        sub = db.get_subscription_current(scope)
        if sub and sub["plan"] == "enterprise":
            return True
        owner = db.get_user(scope) or user
        emails = {str(user["email"] or "").lower(), str(owner["email"] or "").lower()} - {""}
    except (KeyError, IndexError, TypeError):
        return False
    if not emails:
        return False
    conn = db.get_conn()
    try:
        marks = ",".join("?" * len(emails))
        row = conn.execute(f"SELECT 1 FROM quotes WHERE lower(client_email) IN ({marks}) "
                           "AND status IN ('sent', 'accepted') LIMIT 1", tuple(emails)).fetchone()
    except Exception:  # noqa: BLE001 - no quotes table yet means no quotes
        row = None
    finally:
        conn.close()
    return row is not None


def for_client(user) -> list[dict]:
    """The videos this customer may watch, with a file on this server."""
    allowed = {"clients"} | ({"enterprise"} if is_enterprise(user) else set())
    return [{"slug": slug, "title": title, "about": about, "poster": bool(_path(slug, "jpg"))}
            for slug, (aud, _stem, title, about) in VIDEOS.items() if aud in allowed and _path(slug, "mp4")]


def staff_list() -> list[dict]:
    """Every video on this server, with its downloadable files and sizes, for Staff > Resources."""
    out = []
    for slug, (aud, _stem, title, about) in VIDEOS.items():
        files = [{"kind": k, "label": KINDS[k][1], "size": f"{p.stat().st_size / 1_048_576:.1f} MB"}
                 for k in KINDS if (p := _path(slug, k))]
        if files:
            video = _path(slug, "mp4")
            out.append({"slug": slug, "title": title, "about": about, "files": files,
                        "audience": {"clients": "All customers", "enterprise": "Studios and companies",
                                     "staff": "Staff only"}[aud],
                        "updated": time.strftime("%d %b %Y", time.localtime(video.stat().st_mtime)) if video else ""})
    return out


@router.get("/account/resources/video/{slug}.{kind}")
def watch(request: Request, slug: str, kind: str):
    """Plays in the page (never as an attachment), for signed-in customers the video is meant for, and staff."""
    user = A.current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    path = _path(slug, kind) if kind in ("mp4", "jpg") else None
    allowed = user["role"] == "staff" or any(v["slug"] == slug for v in for_client(user)) if path else False
    if not allowed:
        return HTMLResponse("Not found.", status_code=404)
    return FileResponse(path, media_type=KINDS[kind][0], content_disposition_type="inline",
                        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@router.get("/staff/resources/videos/{slug}.{kind}")
def staff_download(request: Request, slug: str, kind: str):
    user = A.current_user(request)
    if not user or user["role"] != "staff":
        return RedirectResponse("/login", status_code=303)
    path = _path(slug, kind)
    if not path:
        return HTMLResponse("Not found.", status_code=404)
    return FileResponse(path, media_type=KINDS[kind][0], filename=path.name, headers={"Cache-Control": "private"})
