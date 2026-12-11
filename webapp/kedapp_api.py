"""KeDApp's editing API: every change a dubbing editor makes, saved the moment it is made.

Each change follows one path (see `_apply`): open the job, make the change in memory, remember the job for undo, speak
again the lines that need it, save, and rebuild the mixed dub. The reply carries only what changed (the lines touched,
the lines gone, the speakers and the undo state), so the page stays quick on a long job. Nothing here decides what a
change means; that is kauli/dub_ops.py. Nothing is ever lost: undo (kedapp_history) can bring back any of the last
sixty changes.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from kauli import dub_ops, timing
from kauli.models import split_off_name_tag
from kauli.pipeline import translate_segment
from kauli.providers import get_mt

from . import kedapp_history as history
from . import kedapp_copy, kedapp_jobs, kedapp_preview, kedapp_render, kedapp_separate, kedapp_state, kedapp_voices
from . import contractors, notifications, typed_language

router = APIRouter(prefix="/staff/kedapp/{order_id}/api")
A = None
WAITING = ("awaiting_review", "editor_returned")      # a dub still being checked: its mix is made on first open
BATCH = 12                                            # lines spoken per request when resynthesizing many at once


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def open_job(request: Request, order_id: str):
    """(user, order) for someone working this dub (staff, or the contractor assigned to it), or an HTTP error."""
    user = A.current_user(request)
    if not user or user["role"] not in ("staff", "voice_actor"):
        raise HTTPException(401, "Sign in as staff.")
    order = A.db.get_order(order_id)
    if user["role"] != "staff" and not contractors.may_edit(user, order):
        raise HTTPException(404, "That dub job does not exist.")
    if not order or not kedapp_jobs.is_dub(order):
        raise HTTPException(404, "That dub job does not exist.")
    return user, order


def staff_job(request: Request, order_id: str):
    """For what only staff decide on a job: cloning a voice, asking the customer, changing the review level."""
    user, order = open_job(request, order_id)
    if user["role"] != "staff":
        raise HTTPException(403, "Only staff can do this.")
    return user, order


def _remix_after_separation(order) -> None:
    """The background is known now: remake the mixed dub and the stems with it under the voices."""
    fresh = A.db.get_order(order["id"])
    with history.lock_for(order["id"]):
        kedapp_render.rebuild_mix(fresh, _load(fresh))


kedapp_separate.on_done = _remix_after_separation


@router.get("/separation")
def separation(request: Request, order_id: str):
    """Where the separation of voices and background has got to (the page asks while it is working)."""
    _user, order = open_job(request, order_id)
    return {"state": kedapp_separate.state(order), "note": kedapp_separate.note(order)}


log = logging.getLogger(__name__)


def _manifest(order) -> str:
    return str(Path(order["outdir"]) / "manifest.json")


def _load(order):
    job = A._load_job(order)
    if job is None:
        raise HTTPException(404, "This job has not finished processing yet.")
    return job


def _views(job) -> dict[str, dict]:
    speakers, named = kedapp_state.speaker_ids(job), kedapp_state.line_names(job)
    return {s.segment_id: kedapp_state.segment_view(s, speakers, named[s.segment_id]) for s in job.segments}


def _reply(order, job, before: set[str], ids: list[str], notices: list[str], mix=None) -> dict:
    """What changed, for the page to fold in. `mix` is the stretches of the mix made again ([start_ms, end_ms]
    pairs), "all" when the whole of it was, or [] when the sound did not change: the page reloads only what it must."""
    ids_now = {s.segment_id: s for s in job.segments}
    speakers, named = kedapp_state.speaker_ids(job), kedapp_state.line_names(job)
    return {
        "ok": True, "notices": notices,
        "segments": [kedapp_state.segment_view(ids_now[i], speakers, named[i])
                     for i in dict.fromkeys(ids) if i in ids_now],
        "removed": sorted(before - set(ids_now)), "speakers": kedapp_state.speakers(job, order),
        "bg_regions": job.bg_regions, "bg_clean": kedapp_state.cleaned(job), "history": history.status(order["outdir"]),
        "mix": "all" if mix is None else mix,
    }


_BURSTS: dict[str, tuple[str, float]] = {}
BURST_S = 120.0                                       # edits to one line this close together are one undo step


def _continues_burst(order, label: str, key: str) -> bool:
    """Whether this change carries on a run of the same kind on the same line (typing in a box saves every moment the
    editor pauses): such a run is one undo step, so undo takes back the whole edit rather than one pause of it."""
    now, last = time.time(), _BURSTS.get(order["id"])
    _BURSTS[order["id"]] = (key, now)
    same = bool(last and last[0] == key and now - last[1] < BURST_S)
    return same and history.status(order["outdir"])["undo_label"] == label


def _voice_line(order, job, seg) -> list[str]:
    """Speaks one line again. If the voice service refuses it, the line stays marked and the editor is told which one,
    so one line never stops the others in the batch from being voiced."""
    try:
        return kedapp_render.resynthesize(order, job, seg, kedapp_jobs.level_for(order))
    except RuntimeError as exc:
        at = f"{seg.start_ms // 60000}:{seg.start_ms // 1000 % 60:02d}"
        return [f"The line at {at} could not be voiced: {exc}"]


def _apply(request: Request, order_id: str, label: str, operate, remake: bool = False, remix: bool = True,
           burst: str | None = None):
    """The one path for a change: operate on the job, remake audio that needs it, remember it for undo, save, remix."""
    _user, order = open_job(request, order_id)
    with history.lock_for(order_id):
        job = _load(order)
        before = {s.segment_id for s in job.segments}
        notices: list[str] = []
        try:
            ids = operate(job)
            for sid in ids if remake else []:
                seg = next((s for s in job.segments if s.segment_id == sid), None)
                if seg and seg.audio_stale and not seg.retain_original and seg.segment_type != "gap":
                    notices += _voice_line(order, job, seg)
        except dub_ops.OpError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        if not (burst and _continues_burst(order, label, burst)):
            history.checkpoint(order["outdir"], label)       # the saved job is still as it was: undo returns to it
        job.save(_manifest(order))
        mix = kedapp_render.rebuild_mix(order, job) if remix else []
        return _reply(order, job, before, ids, notices, mix)


PACE_MARK = "kedapp_pace_v1"
_PACING: set[str] = set()


def _match_pace_once(order) -> None:
    """A dub voiced before every line kept the original speaker's pace is fitted again once, in the background, from
    its unstretched audio: nothing is spoken again, so it costs no voice charges. Undo takes it back."""
    mark = Path(order["outdir"]) / PACE_MARK
    if mark.exists() or order["id"] in _PACING:
        return
    _PACING.add(order["id"])

    def work():
        try:
            with history.lock_for(order["id"]):
                job = _load(order)
                changed = kedapp_render.match_pace(order, job)
                if changed:
                    history.checkpoint(order["outdir"], "Keep the original speakers' pace")
                    job.save(_manifest(order))
                    kedapp_render.rebuild_mix(order, job)
                mark.write_text(f"{changed}\n", encoding="utf-8")
        except Exception:                           # noqa: BLE001 - the editor works as before; the next open tries again
            log.exception("kedapp: matching the speakers' pace failed for %s", order["id"])
        finally:
            _PACING.discard(order["id"])
    threading.Thread(target=work, daemon=True).start()


@router.get("/state")
def state(request: Request, order_id: str):
    """Everything the editor needs. A job still being checked gets its mixed dub and stems made on first open."""
    _user, order = open_job(request, order_id)
    if order["status"] in WAITING:                  # only while the job is being worked on, not once it is finished
        kedapp_copy.ensure(order)                   # a YouTube video is copied onto our storage in the background
        kedapp_separate.ensure(order)               # and the original's voices and background are told apart
        _match_pace_once(order)                     # and a dub voiced before the pace rule keeps the speakers' pace
    with history.lock_for(order_id):
        job = _load(order)
        missing = not kedapp_render.stem_paths(order)["voices"].exists()
        if order["status"] in WAITING and missing and any(s.audio_path for s in job.segments):
            kedapp_render.rebuild_mix(order, job)
        page = kedapp_state.build(order, job)
    if _user["role"] != "staff":                     # cloning and the customer's consent are for staff to handle
        for speaker in page["speakers"]:
            speaker["can_clone"] = speaker["ask_consent"] = False
    return page


@router.post("/segment/{segment_id}/text")
def set_text(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Edit text", lambda job: dub_ops.set_text(job, segment_id, body.get("text", "")),
                  remake=bool(body.get("resynth")), remix=bool(body.get("resynth")), burst=segment_id)


@router.post("/segment/{segment_id}/window")
def set_window(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Change a waveform", lambda job: dub_ops.set_window(
        job, segment_id, int(body["start_ms"]), int(body["end_ms"])), remix=False)


@router.post("/segment/{segment_id}/nudge")
def nudge(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Nudge a line",
                  lambda job: dub_ops.nudge(job, segment_id, int(body.get("delta_ms", 0))), remix=False)


@router.post("/segment/{segment_id}/trim")
def trim(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Trim a line",
                  lambda job: dub_ops.trim_end(job, segment_id, int(body.get("delta_ms", 0))), remix=False)


@router.post("/segment/{segment_id}/resynth")
def resynth(request: Request, order_id: str, segment_id: str, body: Annotated[dict | None, Body()] = None):
    """Speak one line again. With `text` (the words in the box right now) the line takes those words first, in this same
    request, so it is always the words the editor sees that are spoken."""
    text = (body or {}).get("text")

    def force(job):
        if isinstance(text, str):
            return dub_ops.set_text(job, segment_id, text)           # sets the words and marks the line out of date
        dub_ops.mark_stale(dub_ops.find(job, segment_id)[1])
        return [segment_id]
    return _apply(request, order_id, "Resynthesize", force, remake=True)


@router.post("/segment/{segment_id}/flag")
def flag(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    on = bool(body.get("on"))
    return _apply(request, order_id, "Flag a line" if on else "Clear a flag",
                  lambda job: dub_ops.set_flag(job, segment_id, on), remix=False)


@router.post("/segment/{segment_id}/merge")
def merge(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    join = dub_ops.merge_with_previous if body.get("direction") == "previous" else dub_ops.merge_with_next
    return _apply(request, order_id, "Merge lines", lambda job: join(job, segment_id), remix=True)


@router.post("/segment/{segment_id}/split")
def split(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Split a line",
                  lambda job: dub_ops.split_at(job, segment_id, int(body.get("position", 0))), remix=True)


@router.post("/segment/{segment_id}/create")
def create(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Add a line",
                  lambda job: dub_ops.create_beside(job, segment_id, bool(body.get("below", True))), remix=False)


@router.post("/segment/{segment_id}/retain")
def retain(request: Request, order_id: str, segment_id: str):
    return _apply(request, order_id, "Keep the original sound", lambda job: dub_ops.retain_original(job, segment_id))


@router.post("/segment/{segment_id}/restore")
def restore(request: Request, order_id: str, segment_id: str):
    return _apply(request, order_id, "Add a voice back", lambda job: dub_ops.restore_voice(job, segment_id))


@router.post("/segment/{segment_id}/delete")
def delete(request: Request, order_id: str, segment_id: str):
    return _apply(request, order_id, "Delete a line", lambda job: dub_ops.delete_segment(job, segment_id))


@router.post("/speaker/{speaker_id}/name")
def speaker_name(request: Request, order_id: str, speaker_id: str, body: Annotated[dict, Body()]):
    """Name a speaker (an empty name takes the name away). Every line of theirs shows it."""
    return _apply(request, order_id, "Name a speaker",
                  lambda job: dub_ops.rename_speaker(job, speaker_id, str(body.get("name", ""))), remix=False)


@router.post("/speaker/{speaker_id}/merge")
def merge_speaker(request: Request, order_id: str, speaker_id: str, body: Annotated[dict, Body()]):
    """One person under two labels: every line of this speaker becomes the other's, in the other's voice."""
    into = str(body.get("into", ""))
    return _apply(request, order_id, "Merge two speakers", lambda job: dub_ops.merge_speakers(job, speaker_id, into),
                  remix=False)


@router.post("/speaker/{speaker_id}/subtitles")
def speaker_subtitles(request: Request, order_id: str, speaker_id: str, body: Annotated[dict, Body()]):
    """Leave a speaker's lines out of the delivered subtitles, or put them back (their voice is not touched)."""
    def choose(job):
        job.speaker_subtitle_included[speaker_id] = bool(body.get("on", True))
        return []
    return _apply(request, order_id, "Change who is subtitled", choose, remix=False)


@router.get("/speaker-sample")
def speaker_sample(request: Request, order_id: str, speaker: str):
    """A few seconds of a speaker's own voice from the original (their longest line), to tell by ear who is who."""
    _user, order = open_job(request, order_id)
    path = kedapp_state.sample_clip(order, _load(order), speaker)
    if path is None:
        raise HTTPException(404, "There is no line of theirs to play.")
    return Response(path.read_bytes(), media_type="audio/wav", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/segment/{segment_id}/retranslate")
def retranslate(request: Request, order_id: str, segment_id: str):
    """Translate one line again from its original words, as Ereri does, replacing what was written in its box, and
    speak it. Undo brings the old words back."""
    _user, order = open_job(request, order_id)

    def again(job):
        _i, seg = dub_ops.find(job, segment_id)
        if seg.segment_type == "gap" or seg.retain_original:
            raise dub_ops.OpError("This line has no words to translate.")
        tag, _rest = split_off_name_tag(seg.final_text.strip())
        cps = timing.DEFAULT_CPS.get(order["target_lang"], 14.0)
        try:
            translate_segment(seg, get_mt(order["mt"]), typed_language.source_for(order, seg), order["target_lang"],
                              cps, all_segments=job.segments)
        except Exception as exc:  # noqa: BLE001 - a provider failure is shown to the editor, the line stays as it was
            raise dub_ops.OpError(f"The translation could not be made just now ({exc}).") from exc
        if tag and not split_off_name_tag(seg.final_text.strip())[0]:
            seg.edited_text = f"{tag} {seg.final_text.strip()}"          # the speaker's name stays in front
        seg.translation_stale = False
        dub_ops.mark_stale(seg)
        return [segment_id]
    return _apply(request, order_id, "Translate a line again", again, remake=True)


@router.post("/segment/{segment_id}/speaker")
def speaker(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Change the speaker",
                  lambda job: dub_ops.set_speaker(job, segment_id, str(body.get("speaker_id", ""))), remix=False)


@router.post("/segment/{segment_id}/volume")
def volume(request: Request, order_id: str, segment_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Change the volume",
                  lambda job: dub_ops.set_volume(job, segment_id, float(body.get("db", 0))))


@router.post("/retained")
def retained(request: Request, order_id: str, body: Annotated[dict, Body()]):
    return _apply(request, order_id, "Keep original sound here", lambda job: dub_ops.add_retained(
        job, int(body["start_ms"]), int(body["end_ms"]), body.get("speaker_id")))


@router.post("/background")
def background(request: Request, order_id: str, body: Annotated[dict, Body()]):
    def level(job):
        dub_ops.set_background(job, int(body["start_ms"]), int(body["end_ms"]), float(body.get("db", 0)))
        return []
    return _apply(request, order_id, "Level the background", level)


def _revoice(job, speaker_ids: set[str]) -> list[str]:
    """Mark every line of these speakers as needing to be spoken again."""
    lines = [s for s in job.segments if s.segment_type != "gap" and (s.speaker_id or "SPEAKER") in speaker_ids]
    for seg in lines:
        if not seg.retain_original:
            dub_ops.mark_stale(seg)
    return [s.segment_id for s in lines]


@router.post("/background/clean")
def background_clean(request: Request, order_id: str, body: Annotated[dict, Body()]):
    """Remove the speech that can still be heard in a selected stretch of the background. Undo brings it back."""
    _user, order = open_job(request, order_id)

    def clean(job):
        total = job.source_duration_ms or max((s.end_ms for s in job.segments), default=0)
        start = max(0, int(body.get("start_ms", 0)))
        kedapp_render.clean_background(order, job, start, min(int(body.get("end_ms", 0)), total))
        return []
    return _apply(request, order_id, "Remove speech from the background", clean)


@router.get("/voice-preview")
def voice_preview(request: Request, order_id: str, speaker: str, kind: str, key: str):
    """Hear a voice before giving it to a speaker. Refinements are passed as query values."""
    _user, order = open_job(request, order_id)
    if request.headers.get("sec-fetch-site") not in (None, "same-origin", "none"):
        raise HTTPException(403, "Open previews from the dubbing editor.")
    tuning = kedapp_voices.clean_tuning(dict(request.query_params))
    try:
        level = kedapp_jobs.level_for(order)
        audio, media = kedapp_preview.preview(order, _load(order), level, speaker, kind, key, tuning)
    except dub_ops.OpError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return Response(audio, media_type=media, headers={"Cache-Control": "private, max-age=3600"})


@router.post("/speaker/{speaker_id}/tune")
def tune_voice(request: Request, order_id: str, speaker_id: str, body: Annotated[dict, Body()]):
    """Keep a refinement of a speaker's voice. Their lines are voiced again to hear it."""
    def refine(job):
        kedapp_voices.tune(job, speaker_id, body)
        return _revoice(job, {speaker_id})
    return _apply(request, order_id, "Refine a voice", refine, remix=False)


@router.post("/ask-clone-consent")
def ask_clone_consent(request: Request, order_id: str):
    """Ask the customer to allow voice cloning. Only they can allow it, from their order page."""
    user, order = staff_job(request, order_id)
    A.db.create_message(order_id, user["id"], "client",
                        "We can dub this with the speakers' own voices. If you have the right and their "
                        "consent to clone them, you can allow voice cloning on this order's page. "
                        "Nothing is cloned unless you do.")
    return {"ok": True}


@router.post("/speaker/{speaker_id}/voice")
def speaker_voice(request: Request, order_id: str, speaker_id: str, body: Annotated[dict, Body()]):
    """Give a speaker another voice. Their lines become stale until they are resynthesized, as the training
    describes."""
    _user, order = open_job(request, order_id)
    level = kedapp_jobs.level_for(order)

    def choose(job):
        kedapp_voices.assign(order, job, level, speaker_id, body.get("kind"), body.get("key"))
        return _revoice(job, {speaker_id})
    return _apply(request, order_id, "Change a voice", choose, remix=False)


@router.get("/voice-recommendations")
def voice_recommendations(request: Request, order_id: str):
    """Kauli's recommended voice for each speaker. Nothing changes until the editor says yes."""
    _user, order = open_job(request, order_id)
    return kedapp_voices.recommendations(order, _load(order), kedapp_jobs.level_for(order))


@router.post("/voice-recommendations")
def apply_voice_recommendations(request: Request, order_id: str, body: Annotated[dict, Body()]):
    """Apply the recommendations the editor was shown, as one step that Undo takes back."""
    _user, order = open_job(request, order_id)
    level = kedapp_jobs.level_for(order)

    def choose(job):
        speakers = {s.speaker_id or "SPEAKER" for s in job.segments if s.segment_type != "gap"}
        changed = set()
        for item in body.get("items") or []:
            sid, kind, key = str(item.get("speaker")), item.get("kind"), item.get("key")
            if sid in speakers and kedapp_voices.current_choice(job, sid) != f"{kind}:{key}":
                kedapp_voices.assign(order, job, level, sid, kind, key)
                changed.add(sid)
        if not changed:
            raise dub_ops.OpError("Those voices are already in use.")
        return _revoice(job, changed)
    return _apply(request, order_id, "Apply Kauli's voice recommendations", choose, remix=False)


@router.post("/resynth-stale")
def resynth_stale(request: Request, order_id: str, body: Annotated[dict | None, Body()] = None):
    """Speak the lines that are out of date, a batch at a time so a long job never waits on one request. `remaining`
    says how many are left; the page asks again until there are none."""
    only = (body or {}).get("speaker_id")
    left: list[int] = [0]

    def batch(job):
        stale = [s.segment_id for s in job.segments if s.audio_stale and not s.retain_original
                 and s.segment_type != "gap" and (not only or (s.speaker_id or "SPEAKER") == only)]
        left[0] = max(0, len(stale) - BATCH)
        return stale[:BATCH]
    reply = _apply(request, order_id, "Resynthesize the lines that need it", batch, remake=True)
    if isinstance(reply, dict):
        reply["remaining"] = left[0]
    return reply


@router.post("/speaker/{speaker_id}/clone")
def clone(request: Request, order_id: str, speaker_id: str):
    """Make this speaker's voice from the customer's own recording (only with the customer's consent)."""
    _user, order = staff_job(request, order_id)
    level = kedapp_jobs.level_for(order)

    def make(job):
        kedapp_voices.clone_speaker(order, job, speaker_id, level)
        ids = [s.segment_id for s in job.segments
               if (s.speaker_id or "SPEAKER") == speaker_id and s.segment_type != "gap"]
        for s in job.segments:
            if s.segment_id in ids and not s.retain_original:
                dub_ops.mark_stale(s)
        return ids
    return _apply(request, order_id, "Clone a voice", make, remix=False)


@router.post("/urgent")
def urgent(request: Request, order_id: str, body: Annotated[dict, Body()]):
    """An editor who cannot carry on tells the team straight away (by email), as well as returning or messaging."""
    user, order = open_job(request, order_id)
    notifications.notify_staff(f"KeDApp: job {order_id[:8]} is blocked",
                               f"{user['email']} cannot carry on with dub job {order_id}.\n\n"
                               f"{str(body.get('text', ''))[:1000]}")
    return {"ok": True}


@router.post("/find")
def find(request: Request, order_id: str, body: Annotated[dict, Body()]):
    _user, order = open_job(request, order_id)
    hits = dub_ops.find_matches(_load(order), body.get("query", ""), bool(body.get("case")), bool(body.get("whole")))
    return {"ok": True, "matches": hits}


@router.post("/replace")
def replace(request: Request, order_id: str, body: Annotated[dict, Body()]):
    def swap(job):
        return dub_ops.replace_in(job, body.get("query", ""), body.get("new", ""), bool(body.get("case")),
                                  bool(body.get("whole")), body.get("only"))
    return _apply(request, order_id, "Find and replace", swap, remix=False)


def _travel(request: Request, order_id: str, step) -> dict:
    _user, order = open_job(request, order_id)
    with history.lock_for(order_id):
        was = _views(_load(order))
        label = step(order["outdir"])
        if label is None:
            return {"ok": False, "error": "There is nothing to go back to."}
        job = _load(order)
        mix = kedapp_render.rebuild_mix(order, job)
        now = _views(job)                                   # only the lines the step changed go back to the page
        reply = _reply(order, job, set(was), [i for i, v in now.items() if was.get(i) != v], [], mix)
        reply["label"] = label
        return reply


@router.post("/undo")
def undo(request: Request, order_id: str):
    return _travel(request, order_id, history.undo)


@router.post("/redo")
def redo(request: Request, order_id: str):
    return _travel(request, order_id, history.redo)


@router.post("/level")
def level(request: Request, order_id: str, body: Annotated[dict, Body()]):
    _user, order = staff_job(request, order_id)
    return {"ok": True, "level": kedapp_jobs.set_level(order_id, body.get("level", ""))}
