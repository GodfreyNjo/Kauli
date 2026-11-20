"""The slide decks staff can download from Staff > Resources: one each for customers, investors, impact partners and
recruiting language experts, as PowerPoint (to edit and present) and PDF (to send and read).

The files live in the private data volume (webapp/data/staff_decks/), not in the repository: the repository is
public, and the investor deck carries real business figures. They are uploaded to the server when they change.
Only staff can download them, and only the names listed in DECKS are ever served, so no path from the address can
reach any other file.
"""
from __future__ import annotations

import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

router = APIRouter()
A = None
DECK_DIR = Path(__file__).parent / "data" / "staff_decks"

# slug: (file stem, title, who it is for, what it covers)
DECKS = {
    "customers": ("Kauli-for-customers", "Kauli for customers", "Creators, media, call centres, education, NGOs",
                  "Human-reviewed accuracy, prices against Rev and 3Play, one-click integrations, the automated "
                  "pipeline, more views from localisation, accessibility, privacy and plans."),
    "investors": ("Kauli-investor-overview", "Investor overview", "Investors and advisers",
                  "Problem, why now, product, market size, business model, competition, real traction, "
                  "go-to-market, impact, roadmap, team and what investment unlocks. Fill in the round before sending."),
    "impact": ("Kauli-impact-partners", "Impact partnerships", "NGOs, disability organisations, donors, government",
               "Closing the digital accessibility gap, local languages, affordable access, dignified work for "
               "Kenyans, work open to persons with disabilities, partnership models and impact reporting."),
    "talent": ("Kauli-language-experts", "Work with Kauli", "Kenyan transcribers, translators, voice actors, editors",
               "Why join, roles, what the work looks like, languages needed, what we look for, the path to paid "
               "work, inclusion and fair standards."),
}
KINDS = {"pptx": "PowerPoint", "pdf": "PDF"}


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)
    app_module.templates.env.globals["staff_decks"] = available


def _size(path: Path) -> str:
    return f"{path.stat().st_size / 1_048_576:.1f} MB"


def available() -> list[dict]:
    """The decks whose files are on this server, with their formats, sizes and dates."""
    out = []
    for slug, (stem, title, audience, about) in DECKS.items():
        files = {kind: DECK_DIR / f"{stem}.{kind}" for kind in KINDS}
        present = {kind: p for kind, p in files.items() if p.exists()}
        if not present:
            continue
        newest = max(p.stat().st_mtime for p in present.values())
        out.append({"slug": slug, "title": title, "audience": audience, "about": about,
                    "updated": time.strftime("%d %b %Y", time.localtime(newest)),
                    "files": [{"kind": kind, "label": KINDS[kind], "size": _size(p)} for kind, p in present.items()]})
    return out


@router.get("/staff/resources/decks/{slug}.{kind}")
def download_deck(request: Request, slug: str, kind: str):
    user = A.current_user(request)
    if not user or user["role"] != "staff":
        return RedirectResponse("/login")
    if slug not in DECKS or kind not in KINDS:
        return HTMLResponse("Not found.", status_code=404)
    stem = DECKS[slug][0]
    path = DECK_DIR / f"{stem}.{kind}"
    if not path.exists():
        return HTMLResponse("Not found.", status_code=404)
    return FileResponse(str(path), filename=f"{stem}.{kind}")
