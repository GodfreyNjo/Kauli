"""What KeDApp's page needs to know about a job, as plain data: the lines, the speakers and their voices, the review
    level,
the customer's notes and glossary, and what undo can do. Built fresh from the saved job on every request, so the page
never
holds a second copy of the truth.
"""
from __future__ import annotations

from pathlib import Path

from kauli import dub_levels, dub_markup, dub_ops
from kauli.models import split_off_name_tag

from . import account_hub, kedapp_copy, kedapp_history, kedapp_jobs, kedapp_render, kedapp_separate, kedapp_voices

A = None
COLORS = 6                       # speaker colours the stylesheet defines; more speakers reuse them in turn


def register(app_module) -> None:
    global A
    A = app_module


def speaker_ids(job) -> list[str]:
    seen: list[str] = []
    for seg in job.segments:
        if seg.segment_type != "gap" and (seg.speaker_id or "SPEAKER") not in seen:
            seen.append(seg.speaker_id or "SPEAKER")
    return seen or ["SPEAKER"]


def line_names(job) -> dict[str, tuple[str, str]]:
    """Per line: (the speaker's name, the original words without the name). A name typed at the start of a line
    ("RIGATHI GACHAGUA: ...") is who is speaking, so it is shown where the machine label (SPK_1) would be and kept
    out of the words. A label with one name on any of its lines carries that name on its other lines too."""
    parsed = []
    for s in job.segments:
        tag, rest = split_off_name_tag(s.source_final_text or "")
        parsed.append((s, tag[:-1].strip() if tag else "", rest))
    theirs: dict[str, set[str]] = {}
    for s, name, _rest in parsed:
        if name:
            theirs.setdefault(s.speaker_id or "SPEAKER", set()).add(name)
    out = {}
    for s, name, rest in parsed:
        sid = s.speaker_id or "SPEAKER"
        only = theirs.get(sid, set())
        sole = next(iter(only)) if len(only) == 1 else ""
        out[s.segment_id] = (job.speaker_display_names.get(sid) or name or sole, rest)
    return out


def segment_view(seg, ids: list[str], named: tuple[str, str] | None = None) -> dict:
    sid = seg.speaker_id or "SPEAKER"
    name, source_rest = named or ("", seg.source_final_text)
    tag, text = split_off_name_tag(seg.final_text.strip())
    # The voice never reads the name (see kedapp_render._speakable), so it is not shown among the words either; saving a
    # line puts it back (dub_ops.set_text), so captions keep it.
    shown = name if name and name != sid else (tag[:-1].strip() if tag else "")
    return {
        "id": seg.segment_id, "type": seg.segment_type, "speaker": sid, "speaker_name": shown,
        "color": ids.index(sid) % COLORS if sid in ids else 0,
        "source_start": seg.start_ms, "source_end": seg.end_ms, "source_text": source_rest,
        "start": seg.slot_start_ms, "end": seg.slot_end_ms, "text": text, "written": dub_markup.written_text(text),
        "rate": dub_ops.speech_rate(seg), "flags": dub_ops.flags(seg), "retain": seg.retain_original,
        "flagged": seg.editor_flag,
        "volume_db": seg.volume_db, "stale": seg.audio_stale, "has_audio": bool(seg.audio_path),
        "spoken_ms": seg.rendered_duration_ms or 0,
        "markup": kedapp_render.markup_problems(seg),
    }


def segments(job) -> list[dict]:
    ids, named = speaker_ids(job), line_names(job)
    return [segment_view(s, ids, named[s.segment_id]) for s in job.segments]


def _voice_options(order, level: str) -> list[dict]:
    options = []
    for key, info in A.PIPER_VOICES.items():
        if (A.PROJECT_ROOT / info["path"]).exists():
            options.append({"kind": "piper", "key": key, "label": info["label"]})
    if order["tts"] == "azure":
        options += [{"kind": "azure", "key": k, "label": v} for k, v in A._AZURE_VOICE_LABELS.items()]
    return options + kedapp_voices.options(order, level)


def _voice_label(job, sid: str) -> str:
    if sid in job.speaker_clones and job.speaker_voice_names.get(sid) == kedapp_voices.PREFIX + job.speaker_clones[sid]:
        return "Cloned voice"
    if job.speaker_voice_names.get(sid, "").startswith(kedapp_voices.PREFIX):
        return kedapp_voices.label(job.speaker_voice_names[sid])
    if sid in job.speaker_voice_names:
        return A._AZURE_VOICE_LABELS.get(job.speaker_voice_names[sid], job.speaker_voice_names[sid])
    path = job.speaker_voices.get(sid)
    for info in A.PIPER_VOICES.values():
        if path and path.endswith(info["path"]):
            return info["label"]
    return "Default voice"


def speakers(job, order) -> list[dict]:
    level = kedapp_jobs.level_for(order)
    options, can_clone = _voice_options(order, level), kedapp_voices.can_clone(order, level)
    out, named = [], line_names(job)
    for n, sid in enumerate(speaker_ids(job)):
        theirs = [s for s in job.segments if (s.speaker_id or "SPEAKER") == sid]
        names = {named[s.segment_id][0] for s in theirs} - {"", sid}            # one name for the label: show it
        label = next(iter(names)) if len(names) == 1 else ""
        stale = sum(1 for s in theirs if s.audio_stale and not s.retain_original)
        out.append({"id": sid, "name": label, "color": n % COLORS, "voice": _voice_label(job, sid), "stale": stale,
                    "options": options, "cloned": sid in job.speaker_clones, "can_clone": can_clone,
                    "current": kedapp_voices.current_choice(job, sid), "tuning": job.speaker_voice_tuning.get(sid, {}),
                    "ask_consent": not order["voice_clone_consent_given_at"] and kedapp_voices.allowed(order, level)})
    return out


def cleaned(job) -> list[dict]:
    """The stretches of background that had speech removed again (the page marks them; file paths stay here)."""
    return [{"start_ms": c["start_ms"], "end_ms": c["end_ms"]} for c in job.bg_clean]


def profile(order) -> dict:
    """The translation profile: the customer's notes and glossary for this job."""
    terms = [{"term": r["term"], "variants": r["variants"] or ""} for r in account_hub.list_vocab(order["client_id"])]
    return {"notes": order["instr_notes"] or "", "glossary": terms}


def media_urls(order, job) -> dict:
    base = f"/staff/kedapp/{order['id']}/media"
    stems = kedapp_render.stem_paths(order)
    youtube = order["source_youtube_id"] or None
    copy = kedapp_copy.state(order)
    is_file_video = Path(order["audio_path"] or "").suffix.lower() in (".mp4", ".mov", ".webm", ".m4v", ".mkv")
    # A YouTube order plays from our own copy once the system has made it (it does so by itself), and from YouTube until
    # then; with a copy, the editor can still choose to play from YouTube.
    return {"video": f"{base}/video", "mix": f"{base}/mix", "voices": f"{base}/voices", "bed": f"{base}/bed",
            "vocals": f"{base}/vocals", "separation": kedapp_separate.state(order),
            "separation_note": kedapp_separate.note(order),
            "has_stems": stems["voices"].exists(), "youtube": youtube, "copy": copy,
            "has_video": bool(youtube) or copy == "ready" or is_file_video}


def build(order, job) -> dict:
    level = kedapp_jobs.level_for(order)
    return {
        "order": {"id": order["id"], "source_lang": order["source_lang"], "target_lang": order["target_lang"],
                  "duration_ms": job.source_duration_ms, "status": order["status"],
                  "deadline_at": order["deadline_at"]},
        "level": {"key": level, "label": dub_levels.LABELS[level], "checklist": dub_levels.CHECKLISTS[level],
                  "emotion": dub_levels.allows(level, "emotion"), "abilities": dub_levels.table()},
        "segments": segments(job), "speakers": speakers(job, order),
        "bg_regions": job.bg_regions, "bg_clean": cleaned(job), "profile": profile(order),
        "media": media_urls(order, job),
        "history": kedapp_history.status(order["outdir"]),
        "tags": {"pause": dub_markup.PAUSE_MS, "break": dub_markup.SHORT_BREAK_MS},
    }
