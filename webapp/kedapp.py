"""KeDApp: the editor staff use for dubbing jobs, the way they use Ereri for transcript jobs.

There is no separate list or tab. A dub is an ordinary order in the ordinary Jobs list; opening it from there lands
here instead of in Ereri (see `opens_here`, used by the order's editor route), and finishing or returning it uses the
same order routes Ereri uses. This module is the page (the editor and the dubbing guide); the editing itself is
kedapp_api.py. The name is Kenyan Dubbing App; Ereri is the transcript editor.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from kauli import dub_levels

from . import contractors
from . import dub_flow, kedapp_api, kedapp_jobs, kedapp_media, kedapp_render, kedapp_state

router = APIRouter(prefix="/staff/kedapp")
A = None


def register(app_module) -> None:
    global A
    A = app_module
    for module in (kedapp_api, kedapp_media, kedapp_render, kedapp_state):
        module.register(app_module)
    app_module.app.include_router(router)


def opens_here(order, app: str = "") -> bool:
    """Whether this order opens in KeDApp: a dub does once its transcript is approved, unless Ereri was asked for."""
    return kedapp_jobs.is_dub(order) and app != "ereri" and dub_flow.stage(order) != dub_flow.TRANSCRIPT


def _staff(request: Request):
    user = A.current_user(request)
    return user if user and user["role"] == "staff" else None


@router.get("/guide", response_class=HTMLResponse)
def guide(request: Request):
    """The dubbing guide: how to do the work in KeDApp, from opening a job to finishing it."""
    user = _staff(request)
    if not user:
        return RedirectResponse("/login")
    return A.templates.TemplateResponse(request, "kedapp_guide.html", {
        "user": user, "levels": dub_levels.table(), "checklists": dub_levels.CHECKLISTS, "labels": dub_levels.LABELS})


@router.get("/{order_id}/editor", response_class=HTMLResponse)
def editor(request: Request, order_id: str):
    user = A.current_user(request)
    order = A.db.get_order(order_id)
    if not _staff(request) and not contractors.may_edit(user, order):
        return RedirectResponse("/login")
    if not kedapp_jobs.is_dub(order) or dub_flow.stage(order) == dub_flow.TRANSCRIPT:
        return RedirectResponse(f"/staff/orders/{order_id}/editor?app=ereri", status_code=303)
    if A._load_job(order) is None:
        return HTMLResponse("Job hasn't finished processing yet - nothing to edit.", status_code=404)
    finished = order["status"] in ("ready_for_delivery", "delivered", "editor_returned", "returned_to_client")
    staff = user["role"] == "staff"
    return A.templates.TemplateResponse(request, "kedapp_editor.html", {
        "user": user, "order": order, "return_reasons": A.db.RETURN_REASONS, "can_finish": staff and not finished,
        "is_staff": staff,
        "level": kedapp_jobs.level_for(order)})
