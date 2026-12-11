"""What a dubbing editor can do to the lines of a job, as plain functions on the Job (no files, no web, no audio).

Every change that alters what the voice will say or when it says it marks the line `audio_stale`: the editor then has
to resynthesize it, exactly as the training says ("every time you change a waveform or a text segment, resynthesize").
Changes to loudness do not, because the audio itself is unchanged. The web layer (webapp/kedapp_api.py) saves the job
and makes the audio; this module only decides what the job should look like afterwards, so every rule is testable on
its own.
"""
from __future__ import annotations

import re
import uuid

from . import timing
from .dub_markup import spoken_text
from .models import split_off_name_tag

MIN_SLOT_MS = 200
MIN_NEW_SEGMENT_MS = 600
VOLUME_RANGE_DB = (-30.0, 12.0)
TOO_FAST_ABOVE = 1.10           # the voice needs to be played this much faster than it was spoken to fit its window
TOO_SLOW_BELOW = 0.75           # stretched this slow to fill its window, a voice sounds dragged
ENDS_EARLY_BELOW = 0.6          # a dub window this much shorter than the original: the voice stops before the lips do
RUNS_LONG_ABOVE = 1.6           # ...or this much longer: it carries on after they stop
NO_AUDIO = ("gap",)
MAX_CLEAN_MS = 120_000        # the longest stretch of background cleaned in one go
FIT_REASONS = ("stretch_cap_exceeded", "emergency_stretch_applied")


class OpError(ValueError):
    """The change cannot be made; the message is shown to the editor as it is."""


def _speech(job) -> list:
    return [s for s in job.segments if s.segment_type not in NO_AUDIO]


def find(job, segment_id: str):
    for i, seg in enumerate(job.segments):
        if seg.segment_id == segment_id:
            return i, seg
    raise OpError("That line is not in this job any more. Refresh the page.")


def reindex(job) -> None:
    job.segments.sort(key=lambda s: (s.slot_start_ms, s.start_ms))
    for i, seg in enumerate(job.segments):
        seg.index = i


def _new_id() -> str:
    return "d" + uuid.uuid4().hex[:8]


def mark_stale(seg) -> None:
    """The audio no longer matches the text, window or voice: it plays as before until it is resynthesized."""
    seg.audio_stale = True


def _forget_audio(seg) -> None:
    """The old audio cannot be right at all (the line was joined or cut): the line has none until it is
    resynthesized."""
    seg.audio_path, seg.natural_ms, seg.rendered_duration_ms = None, None, None
    seg.review_reasons = [r for r in seg.review_reasons if r not in FIT_REASONS]
    seg.audio_stale = True


def set_text(job, segment_id: str, text: str) -> list[str]:
    _, seg = find(job, segment_id)
    if seg.retain_original:
        raise OpError("This line keeps the original sound. Add a voice to it first.")
    text = text.strip()
    tag, _ = split_off_name_tag(seg.final_text.strip())
    if text and tag and not split_off_name_tag(text)[0]:       # the editor shows the name apart from the words
        text = f"{tag} {text}"
    seg.edited_text = text or None
    seg.translation_stale = False
    mark_stale(seg)
    return [seg.segment_id]


def set_flag(job, segment_id: str, on: bool) -> list[str]:
    """Mark a line to come back to, or clear the mark. It changes nothing about the audio."""
    _, seg = find(job, segment_id)
    seg.editor_flag = bool(on)
    return [seg.segment_id]


def set_window(job, segment_id: str, start_ms: int, end_ms: int) -> list[str]:
    """Move or stretch where the dubbed voice sits. The voice is fitted to this window the next time it is made."""
    _, seg = find(job, segment_id)
    total = job.source_duration_ms or max((s.end_ms for s in job.segments), default=0)
    start_ms = max(0, int(start_ms))
    end_ms = min(int(end_ms), total) if total else int(end_ms)
    if end_ms - start_ms < MIN_SLOT_MS:
        raise OpError("A voice needs at least a fifth of a second.")
    seg.dub_start_ms, seg.dub_end_ms = start_ms, end_ms
    seg.budget_ms = end_ms - start_ms
    mark_stale(seg)
    reindex(job)
    return [seg.segment_id]


def nudge(job, segment_id: str, delta_ms: int) -> list[str]:
    _, seg = find(job, segment_id)
    return set_window(job, segment_id, seg.slot_start_ms + delta_ms, seg.slot_end_ms + delta_ms)


def trim_end(job, segment_id: str, delta_ms: int) -> list[str]:
    _, seg = find(job, segment_id)
    return set_window(job, segment_id, seg.slot_start_ms, seg.slot_end_ms + delta_ms)


def set_volume(job, segment_id: str, db: float) -> list[str]:
    _, seg = find(job, segment_id)
    seg.volume_db = round(max(VOLUME_RANGE_DB[0], min(VOLUME_RANGE_DB[1], float(db))), 1)
    return [seg.segment_id]


def set_speaker(job, segment_id: str, speaker_id: str) -> list[str]:
    _, seg = find(job, segment_id)
    seg.speaker_id = speaker_id or None
    mark_stale(seg)
    return [seg.segment_id]


def merge_speakers(job, speaker_id: str, into: str) -> list[str]:
    """One person was given two labels (a long recording's speaker detection can lose track and start a new one).
    Every line of `speaker_id` becomes `into`'s, in `into`'s voice; the lines whose voice changes need speaking again.
    The label's own name, voice and refinements go with it."""
    if speaker_id == into:
        raise OpError("Choose a different speaker.")
    ids = {s.speaker_id or "SPEAKER" for s in job.segments if s.segment_type not in NO_AUDIO}
    if speaker_id not in ids or into not in ids:
        raise OpError("That speaker is not in this job.")
    def voice(sid):
        return job.speaker_voice_names.get(sid) or job.speaker_voices.get(sid) or ""
    same_voice = voice(speaker_id) == voice(into)
    moved = [s for s in job.segments if s.segment_type not in NO_AUDIO and (s.speaker_id or "SPEAKER") == speaker_id]
    for seg in moved:
        seg.speaker_id = None if into == "SPEAKER" else into
        if not same_voice and not seg.retain_original:
            mark_stale(seg)
    for table in (job.speaker_voice_names, job.speaker_voices, job.speaker_display_names, job.speaker_voice_tuning,
                  job.speaker_subtitle_included):
        table.pop(speaker_id, None)
    return [s.segment_id for s in moved]


MAX_NAME_CHARS = 40


def rename_speaker(job, speaker_id: str, name: str) -> list[str]:
    """Give a speaker a name (all their lines show it), or clear it with an empty one. Where their dubbed lines
    carry the old name before the words, it is changed to match so captions agree. Nothing is spoken differently."""
    name = re.sub(r"\s+", " ", name or "").strip()
    if len(name) > MAX_NAME_CHARS:
        raise OpError(f"A name can be {MAX_NAME_CHARS} characters at most.")
    if re.search(r"[<>{}:]", name):
        raise OpError("A name cannot contain < > { } or a colon.")
    lines = [s for s in job.segments if s.segment_type not in NO_AUDIO and (s.speaker_id or "SPEAKER") == speaker_id]
    if not lines:
        raise OpError("That speaker is not in this job.")
    if name:
        job.speaker_display_names[speaker_id] = name
    else:
        job.speaker_display_names.pop(speaker_id, None)
    if name and split_off_name_tag(f"{name}: x")[0]:              # only a real-looking name can lead the words
        for seg in lines:
            tag, rest = split_off_name_tag(seg.final_text.strip())
            if tag and tag[:-1].strip() != name:
                seg.edited_text = f"{name}: {rest}"
    return [s.segment_id for s in lines]


def _join(a: str, b: str) -> str:
    return re.sub(r"\s+", " ", f"{a} {b}").strip()


def merge_with_next(job, segment_id: str) -> list[str]:
    """Join a line with the one after it (the same speaker, in order): one sentence in one piece spreads out the
    speech."""
    i, first = find(job, segment_id)
    later = [s for s in job.segments[i + 1:] if s.segment_type not in NO_AUDIO]
    if first.segment_type in NO_AUDIO or not later:
        raise OpError("There is no line after this one to join.")
    second = later[0]
    if (first.speaker_id or None) != (second.speaker_id or None):
        raise OpError("The next line is a different speaker, so it cannot be joined.")
    first.source_transcript = _join(first.source_final_text, second.source_final_text)
    first.source_edited_transcript = None
    first.edited_text = _join(first.final_text, second.final_text) or None
    first.words = list(first.words) + list(second.words)
    start, end = first.slot_start_ms, max(first.slot_end_ms, second.slot_end_ms)
    first.end_ms = max(first.end_ms, second.end_ms)
    first.dub_start_ms, first.dub_end_ms, first.budget_ms = start, end, end - start
    first.review_flag = False
    _forget_audio(first)
    job.segments.remove(second)
    reindex(job)
    return [first.segment_id]


def merge_with_previous(job, segment_id: str) -> list[str]:
    i, _ = find(job, segment_id)
    before = [s for s in job.segments[:i] if s.segment_type not in NO_AUDIO]
    if not before:
        raise OpError("There is no line before this one to join.")
    return merge_with_next(job, before[-1].segment_id)


def _split_words(text: str, ratio: float) -> tuple[str, str]:
    words = text.split()
    cut = max(1, min(len(words) - 1, round(len(words) * ratio))) if len(words) > 1 else len(words)
    return " ".join(words[:cut]), " ".join(words[cut:])


def split_at(job, segment_id: str, position: int) -> list[str]:
    """Cut a line in two at the cursor: the text, the window and the source words are shared out in proportion."""
    _, seg = find(job, segment_id)
    text = seg.final_text
    head, tail = text[:position].strip(), text[position:].strip()
    if not head or not tail:
        raise OpError("Put the cursor inside the sentence, with words on both sides, to split it.")
    ratio = len(spoken_text(head)) / max(len(spoken_text(text)), 1)
    second = _clone_empty(seg)
    cut = seg.slot_start_ms + round(seg.slot_ms * ratio)
    source_head, source_tail = _split_words(seg.source_final_text, ratio)
    boundary = seg.start_ms + round(seg.duration_ms * ratio)
    second.start_ms, second.end_ms = boundary, seg.end_ms
    second.dub_start_ms, second.dub_end_ms, second.budget_ms = cut, seg.slot_end_ms, seg.slot_end_ms - cut
    seg.end_ms = boundary
    seg.dub_start_ms, seg.dub_end_ms, seg.budget_ms = seg.slot_start_ms, cut, cut - seg.slot_start_ms
    seg.source_transcript, seg.source_edited_transcript = source_head, None
    second.source_transcript = source_tail
    seg.edited_text, second.edited_text = head, tail
    seg.words, second.words = [], []
    for part in (seg, second):
        _forget_audio(part)
    job.segments.append(second)
    reindex(job)
    return [seg.segment_id, second.segment_id]


def _clone_empty(seg):
    """A new line for the same speaker and languages, with no text, audio or timing of its own yet."""
    from dataclasses import replace
    return replace(seg, segment_id=_new_id(), source_transcript="", source_edited_transcript=None, edited_text=None,
                   literal="", spoken="", words=[], audio_path=None, rendered_duration_ms=None, natural_ms=None,
                   review_flag=False, review_reasons=[], approved=False, retain_original=False, volume_db=0.0,
                   audio_stale=True, translation_stale=False, alternates=[], notes=None)


def create_beside(job, segment_id: str, below: bool = True) -> list[str]:
    """A new empty line just after (or before) this one, in the room there is, for the editor to type into."""
    _, seg = find(job, segment_id)
    new = _clone_empty(seg)
    total = job.source_duration_ms or seg.slot_end_ms + MIN_NEW_SEGMENT_MS
    if below:
        start = seg.slot_end_ms
        end = min(total, start + max(MIN_NEW_SEGMENT_MS, seg.slot_ms // 2))
    else:
        end = seg.slot_start_ms
        start = max(0, end - max(MIN_NEW_SEGMENT_MS, seg.slot_ms // 2))
    if end - start < MIN_SLOT_MS:
        raise OpError("There is no room there. Shorten a neighbouring line first.")
    new.start_ms, new.end_ms = start, end
    new.dub_start_ms, new.dub_end_ms, new.budget_ms = start, end, end - start
    job.segments.append(new)
    reindex(job)
    return [new.segment_id]


def retain_original(job, segment_id: str) -> list[str]:
    """Delete the dubbed voice of a line so the original sound plays (a song, a word taught in its own language)."""
    _, seg = find(job, segment_id)
    seg.retain_original, seg.audio_path, seg.audio_stale = True, None, False
    seg.natural_ms, seg.rendered_duration_ms = None, None
    return [seg.segment_id]


def restore_voice(job, segment_id: str) -> list[str]:
    """Put a dubbed voice back on a line that was keeping the original sound; it needs resynthesis."""
    _, seg = find(job, segment_id)
    if not seg.retain_original:
        raise OpError("This line already has a voice.")
    seg.retain_original = False
    _forget_audio(seg)
    return [seg.segment_id]


def add_retained(job, start_ms: int, end_ms: int, speaker_id: str | None = None) -> list[str]:
    """The "+" on the Original track: a new stretch where the original sound plays instead of a voice."""
    if end_ms - start_ms < MIN_SLOT_MS:
        raise OpError("Drag a little wider: a fifth of a second at least.")
    template = next(iter(_speech(job)), None) or next(iter(job.segments), None)
    if template is None:
        raise OpError("This job has no lines to copy from.")
    seg = _clone_empty(template)
    seg.speaker_id = speaker_id or template.speaker_id
    seg.start_ms, seg.end_ms = int(start_ms), int(end_ms)
    seg.dub_start_ms, seg.dub_end_ms, seg.budget_ms = int(start_ms), int(end_ms), int(end_ms - start_ms)
    seg.retain_original, seg.audio_stale = True, False
    job.segments.append(seg)
    reindex(job)
    return [seg.segment_id]


def delete_segment(job, segment_id: str) -> list[str]:
    """Take a line away completely (only for lines the editor made; a source line keeps the original sound instead)."""
    _, seg = find(job, segment_id)
    if seg.segment_type != "speech" or not (seg.retain_original or not seg.source_final_text.strip()):
        return retain_original(job, segment_id)
    job.segments.remove(seg)
    reindex(job)
    return [segment_id]


def check_clean(start_ms: int, end_ms: int) -> None:
    """A stretch that speech can be removed from again: long enough to hear, short enough to wait for."""
    if end_ms - start_ms < MIN_SLOT_MS:
        raise OpError("Select at least a fifth of a second.")
    if end_ms - start_ms > MAX_CLEAN_MS:
        raise OpError(f"Select {MAX_CLEAN_MS // 1000} seconds or less at a time.")


def set_cleaned(job, start_ms: int, end_ms: int, path: str) -> None:
    """Use the cleaned background in `path` for this stretch; it replaces any earlier cleaning it overlaps."""
    kept = [r for r in job.bg_clean if r["end_ms"] <= start_ms or r["start_ms"] >= end_ms]
    kept.append({"start_ms": int(start_ms), "end_ms": int(end_ms), "path": path})
    job.bg_clean = sorted(kept, key=lambda r: r["start_ms"])


def set_background(job, start_ms: int, end_ms: int, db: float) -> None:
    """Level the original sound under the dub between two times; an overlapping earlier region is cut back."""
    if end_ms - start_ms < MIN_SLOT_MS:
        raise OpError("A volume region needs at least a fifth of a second.")
    db = round(max(VOLUME_RANGE_DB[0], min(VOLUME_RANGE_DB[1], float(db))), 1)
    kept = []
    for r in job.bg_regions:
        if r["end_ms"] <= start_ms or r["start_ms"] >= end_ms:
            kept.append(r)
            continue
        if r["start_ms"] < start_ms:
            kept.append({**r, "end_ms": start_ms})
        if r["end_ms"] > end_ms:
            kept.append({**r, "start_ms": end_ms})
    kept.append({"start_ms": int(start_ms), "end_ms": int(end_ms), "db": db})
    job.bg_regions = sorted((r for r in kept if r["db"] != 0.0 or r is kept[-1]), key=lambda r: r["start_ms"])


def speech_rate(seg) -> float | None:
    """The 1.43x beside a line: how much faster than natural the voice must play to keep the original speaker's pace
    (timing.pace_target_ms; below 1 is slower)."""
    target = timing.pace_target_ms(seg)
    if not seg.natural_ms or not target or seg.retain_original:
        return None
    return round(seg.natural_ms / target, 2)


def flags(seg) -> list[dict]:
    """The guide flags beside a line. They are a prompt to listen, not a verdict: a line that sounds right can keep one.
    A line whose audio is missing or out of date shows only that, because the speed flags describe the old audio."""
    if seg.segment_type in NO_AUDIO or seg.retain_original:
        return []
    if not seg.audio_path:
        return [{"code": "missing_audio", "label": "Missing audio"}] if seg.final_text.strip() else []
    if seg.audio_stale:
        return [{"code": "stale", "label": "Needs resynthesis"}]
    out = []
    rate = speech_rate(seg)
    if rate and rate > TOO_FAST_ABOVE:
        out.append({"code": "too_fast", "label": "Too fast"})
    elif rate and rate < TOO_SLOW_BELOW:
        out.append({"code": "too_short", "label": "Too short"})
    if "stretch_cap_exceeded" in seg.review_reasons:
        out.append({"code": "no_room", "label": "No room: the voice runs over"})
    ratio = seg.slot_ms / max(seg.duration_ms, 1)
    if ratio < ENDS_EARLY_BELOW:
        out.append({"code": "ends_early", "label": "Ends before the original"})
    elif ratio > RUNS_LONG_ABOVE:
        out.append({"code": "runs_long", "label": "Runs past the original"})
    return out


def find_matches(job, query: str, case: bool = False, whole: bool = False) -> list[dict]:
    """Every line whose translated text contains the query, with how many times."""
    if not query:
        return []
    pattern = re.compile((r"\b%s\b" if whole else "%s") % re.escape(query), 0 if case else re.IGNORECASE)
    hits = []
    for seg in _speech(job):
        count = len(pattern.findall(seg.final_text))
        if count and not seg.retain_original:
            hits.append({"segment_id": seg.segment_id, "count": count})
    return hits


def replace_in(job, query: str, new: str, case: bool = False, whole: bool = False,
               only: str | None = None) -> list[str]:
    """Replace the query in one line (`only`) or in every line; changed lines need resynthesis."""
    pattern = re.compile((r"\b%s\b" if whole else "%s") % re.escape(query), 0 if case else re.IGNORECASE)
    changed = []
    for seg in _speech(job):
        if seg.retain_original or (only and seg.segment_id != only):
            continue
        text = pattern.sub(lambda _m: new, seg.final_text)
        if text != seg.final_text:
            seg.edited_text = text
            mark_stale(seg)
            changed.append(seg.segment_id)
    return changed
