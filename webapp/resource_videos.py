"""Kauli's own videos, kept on this server rather than on YouTube: a walk-through for every customer, one for studios
and production houses, and the promos.

Customers watch them under Resources while signed in, and a new account is offered the walk-through once, in a
welcome window on its first visit to Home. Once a video is on YouTube, put its id in YOUTUBE and it plays from there;
until then it plays from this server, with no download button or link. Staff download every file from
Staff > Resources.

The files live in the private data volume (webapp/data/resource_videos/), not in the repository, and are uploaded
to the server when they change. Only the names listed in VIDEOS are ever served, so no path from the address can
reach any other file.
"""
from __future__ import annotations

import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

router = APIRouter()
A = None
VIDEO_DIR = Path(__file__).parent / "data" / "resource_videos"

# slug: who sees it ("clients": a video in Resources, "link": only a link to it on YouTube, "staff"), file stem,
# title, what it shows
VIDEOS = {
    "getting-started": ("clients", "kauli-getting-started", "Getting started with Kauli",
                        "Your home, placing an order, your transcript, downloads, dubbing, billing and help."),
    "studios": ("link", "kauli-for-studios", "Kauli for studios and production houses",
                "Dubbing levels, asking for a quote, approving it, your project page and delivery."),
    "promo-dubbing": ("staff", "kauli-dubbing-promo", "See Kauli dub a video",
                      "A product video in English, then dubbed into Spanish, German, Chinese and Swahili."),
    "promo-translation": ("staff", "kauli-translation-promo", "Translate any recording",
                          "Every word written down and translated, with speakers labeled and lines timed."),
}
# The YouTube id of each video once it is uploaded (the part after youtu.be/), e.g. "getting-started": "i6R3flz8V1I".
YOUTUBE = {"getting-started": "C3SgAfzaoF8", "studios": "IDW9TOdnkhk", "promo-dubbing": "WhluyfO2DTA",
           "promo-translation": "p3Dn8uO-0-c"}
# Promos also shown on a public page once on YouTube: slug -> (poster in webapp/static, title).
PUBLIC = {"promo-dubbing": ("/static/demo/promo-dubbing.jpg", "See Kauli dub a video"),
          "promo-translation": ("/static/demo/promo-translation.jpg", "Translate any recording")}
KINDS = {"mp4": ("video/mp4", "Video"), "jpg": ("image/jpeg", "Thumbnail"), "srt": ("text/plain", "Captions")}
FILE_KINDS = {"mp4": "", "jpg": "-thumbnail", "srt": ""}      # the thumbnail is <stem>-thumbnail.jpg


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)
    app_module.templates.env.globals["staff_videos"] = staff_list
    app_module.templates.env.globals["welcome_video"] = welcome_video
    app_module.templates.env.globals["public_promo"] = public
    app_module.templates.env.globals["video_links"] = links


def _path(slug: str, kind: str) -> Path | None:
    if slug not in VIDEOS or kind not in KINDS:
        return None
    path = VIDEO_DIR / f"{VIDEOS[slug][1]}{FILE_KINDS[kind]}.{kind}"
    return path if path.is_file() else None


def for_client(user) -> list[dict]:
    """The videos customers may watch: on YouTube once uploaded, else from this server."""
    out = []
    for slug, (aud, _stem, title, about) in VIDEOS.items():
        youtube = YOUTUBE.get(slug, "")
        if aud == "clients" and (youtube or _path(slug, "mp4")):
            out.append({"slug": slug, "title": title, "about": about, "youtube": youtube,
                        "poster": bool(_path(slug, "jpg"))})
    return out


def links() -> list[dict]:
    """Videos customers get as a plain link to YouTube (no player), e.g. the studios video."""
    return [{"title": title, "url": f"https://youtu.be/{YOUTUBE[slug]}"}
            for slug, (aud, _stem, title, _about) in VIDEOS.items() if aud == "link" and YOUTUBE.get(slug)]


def welcome_video(user) -> dict | None:
    """The walk-through, offered once to a new customer on Home (closing it, either way, counts as seen)."""
    try:
        if not user or user["role"] != "client" or user["onboarding_tour_seen_at"] or dict(user).get("is_guest"):
            return None
    except (KeyError, IndexError, TypeError):
        return None
    return next((v for v in for_client(user) if v["slug"] == "getting-started"), None)


def public(slug: str) -> dict | None:
    """A promo for a public page (only once it is on YouTube, which is contacted only when play is pressed)."""
    if slug not in PUBLIC or not YOUTUBE.get(slug):
        return None
    poster, title = PUBLIC[slug]
    return {"youtube": YOUTUBE[slug], "poster": poster, "title": title}


def staff_list() -> list[dict]:
    """Every video on this server, with its downloadable files and sizes, for Staff > Resources."""
    out = []
    for slug, (aud, _stem, title, about) in VIDEOS.items():
        files = [{"kind": k, "label": KINDS[k][1], "size": f"{p.stat().st_size / 1_048_576:.1f} MB"}
                 for k in KINDS if (p := _path(slug, k))]
        if files:
            video = _path(slug, "mp4")
            out.append({"slug": slug, "title": title, "about": about, "files": files,
                        "audience": {"clients": "Customers (Resources)", "link": "Customers (a link)",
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
    allowed = (user["role"] == "staff" or VIDEOS[slug][0] == "clients") if path else False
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
