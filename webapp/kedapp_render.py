"""Making the audio for KeDApp: speak one line, fit it to its window, and rebuild the mixed dub.

Every file is written under a new name (`<line>_v<n>.wav`), never over an old one, so undo can bring back a manifest
whose audio files are all still there. The line's voice comes from the same place the rest of Kauli gets it (the
order's dub voice and the speaker voices), so a line made here sounds like the lines made by the pipeline.
"""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path

import numpy as np

from kauli import directions, dub_markup, dub_mix, dub_ops, timing
from kauli.mixer import extract_audio_window, read_wav_mono, write_wav_mono
from kauli.models import split_off_name_tag
from kauli.pipeline import apply_stretch_fit, spell_out_text, strip_bracket_tags_for_tts
from kauli.providers import get_tts, separate

from . import kedapp_mixcache, kedapp_preview, kedapp_voices

A = None



def register(app_module) -> None:
    global A
    A = app_module
    kedapp_voices.register(app_module)
    kedapp_preview.register(app_module)


def _segments_dir(order) -> Path:
    path = Path(order["outdir"]) / "segments"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _new_name(seg, suffix: str = "") -> str:
    return f"{seg.segment_id}_v{uuid.uuid4().hex[:6]}{suffix}.wav"


def _speakable(seg) -> str:
    """The text a voice reads for this line, still carrying the dubbing tags. It is what the editor sees in the line's
    box: a speaker's name in front of the words is shown apart from the box and is not read, anything else is."""
    _tag, text = split_off_name_tag(seg.final_text.strip())
    text = strip_bracket_tags_for_tts(directions.as_tags(text)).strip()     # directions kept as tags, captions dropped
    text = re.sub(r"^>>\s*", "", text).replace("--", "—")             # Ereri's crosstalk mark is not read; -- is a dash
    return spell_out_text(dub_markup.spoken_text(text)) if seg.spell_out else text


def spoken_words(seg) -> str:
    """The words a voice would read for this line now: when they change, the line's audio is out of date."""
    return _speakable(seg)


def audio_fingerprint(job, seg) -> str:
    """What a line's audio was made from: its spoken words, its window, and its speaker's voice. Audio kept for one
    provider is only taken back when this has not changed."""
    speaker = seg.speaker_id or "SPEAKER"
    voice = job.speaker_voice_names.get(speaker) or job.speaker_voices.get(speaker) or ""
    raw = f"{_speakable(seg)}|{seg.slot_start_ms}|{seg.slot_end_ms}|{voice}|{seg.spell_out}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


_SOUND_TAG = re.compile(r"\[[^\]]*\]")


def has_words(text: str) -> bool:
    """Whether a chunk has anything to read once its sound tags ("[laughs]") are set aside."""
    return bool(re.search(r"[^\W_]", _SOUND_TAG.sub("", text)))


def _say(provider, text: str, part: Path, voice_id) -> bool:
    """Speaks one chunk. A chunk that is only a sound ("[laughs]") gets a breath after it for the voice to act on,
    because the voice service refuses a request with no words; if it still refuses, the chunk stays silent."""
    if has_words(text):
        provider.synthesize(text, str(part), voice_id=voice_id)
        return True
    try:
        provider.synthesize(f"{text} ...", str(part), voice_id=voice_id)
        return True
    except RuntimeError:
        return False


def _speak_chunks(plan: dub_markup.Plan, provider, voice_id, directory: Path, stem: str) -> tuple[Path, int]:
    """Read each chunk, put the planned pauses between them, and write one wav. Returns (path, duration in ms)."""
    rate = provider.sample_rate
    pieces = []
    for n, (text, pause_ms) in enumerate(plan.chunks):
        part = directory / f"{stem}_c{n}.wav"
        if not _say(provider, text, part, voice_id):
            pieces.append(np.zeros(int(rate * pause_ms / 1000), dtype=np.float32))
            continue
        data, sr = read_wav_mono(str(part))
        pieces.append(data)
        pieces.append(np.zeros(int(sr * pause_ms / 1000), dtype=np.float32))
        part.unlink(missing_ok=True)
    joined = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    out = directory / f"{stem}.wav"
    write_wav_mono(str(out), joined, rate)
    return out, int(len(joined) / rate * 1000)


def resynthesize(order, job, seg, level: str) -> list[str]:
    """Speak one line again from its current text and window. Returns any markup problems to show the editor."""
    text = _speakable(seg)
    speaker = kedapp_voices.route(order, job, seg, level, text)
    provider, voice = speaker.provider, speaker.voice
    plan = dub_markup.plan(text, provider.name, kedapp_voices.may_act(order, level))
    if not plan.chunks:
        seg.audio_path, seg.natural_ms, seg.rendered_duration_ms, seg.audio_stale = None, None, None, False
        return speaker.notices + plan.problems
    directory = _segments_dir(order)
    raw, natural = _speak_chunks(plan, provider, voice, directory, _new_name(seg, "_raw")[:-4])
    _fit(seg, raw, natural, directory)
    seg.voice_id = voice or provider.name
    seg.audio_stale = False
    return speaker.notices + plan.problems


def _fit(seg, raw: Path, natural: int, directory: Path) -> None:
    """Fit a line's spoken audio to the original speaker's pace (pipeline.apply_stretch_fit) and keep every version."""
    seg.review_reasons = [r for r in seg.review_reasons if r not in dub_ops.FIT_REASONS]
    seg.time_stretch_pct = 0.0
    seg.natural_ms = natural
    fitted, rendered = apply_stretch_fit(seg, raw, natural, directory)
    if fitted != raw:                                   # the fit step reuses one file name per line: keep every version
        versioned = directory / _new_name(seg, "_fit")
        Path(fitted).replace(versioned)
        fitted = versioned
    seg.audio_path, seg.rendered_duration_ms = str(fitted), rendered


def _unstretched(seg, directory: Path) -> Path | None:
    """The voice as it was spoken, before any fit, for the audio the line has now: a KeDApp voice keeps its
    "_raw" file beside the fitted one, and the first dubbing pass keeps "<line>.wav" beside "<line>_fit.wav"."""
    current = Path(seg.audio_path or "")
    if not current.is_file():
        return None
    if current.name.endswith("_raw.wav") or current.name == f"{seg.segment_id}.wav":
        return current
    if current.name == f"{seg.segment_id}_fit.wav":
        first = current.with_name(f"{seg.segment_id}.wav")
        return first if first.is_file() else None
    made = current.stat().st_mtime + 2
    raws = [p for p in directory.glob(f"{seg.segment_id}_v*_raw.wav") if p.stat().st_mtime <= made]
    return max(raws, key=lambda p: p.stat().st_mtime) if raws else None


def match_pace(order, job) -> int:
    """Fit the lines' existing voices to the original speakers' pace again, from the unstretched audio, without
    speaking anything again (no voice charges). Returns how many lines changed."""
    directory = _segments_dir(order)
    changed = 0
    for seg in job.segments:
        if seg.segment_type in dub_ops.NO_AUDIO or seg.retain_original or seg.audio_stale or not seg.audio_path:
            continue
        raw = _unstretched(seg, directory)
        if raw is None:
            continue
        data, sr = read_wav_mono(str(raw))
        natural = int(len(data) / sr * 1000)
        target = timing.pace_target_ms(seg)
        near = abs(timing.required_stretch_pct(natural, target)) <= 1.0
        goal = natural if near else timing.paced_goal_ms(natural, target)
        if abs(goal - (seg.rendered_duration_ms or 0)) <= max(20, goal // 100):
            continue                                    # already at the pace: leave the file as it is
        _fit(seg, raw, natural, directory)
        changed += 1
    return changed


def _on_disk(paths) -> set[str]:
    """Which of these files exist, found by listing each folder once rather than asking about every file (a long
    dub has hundreds of clips, and asking one by one was most of an edit's wait)."""
    found: set[str] = set()
    for folder in {os.path.dirname(os.path.normpath(p)) for p in paths if p}:
        try:
            with os.scandir(folder or ".") as entries:
                found.update(os.path.normpath(os.path.join(folder, e.name)) for e in entries)
        except OSError:
            continue
    return found


def _original_clip(order, seg, sample_rate: int, known: set[str] | None = None) -> str | None:
    """The original sound for a retained line, cut from the uploaded file (cached by window)."""
    start, end = seg.slot_start_ms, seg.slot_end_ms
    path = _segments_dir(order) / f"{seg.segment_id}_orig_{start}_{end}.wav"
    there = os.path.normpath(path) in known if known is not None else path.exists()
    if not there and not extract_audio_window(order["audio_path"], start, end, str(path), sample_rate):
        return None
    return str(path)


_PEOPLE_SOUNDS = re.compile(r"laugh|applau|cheer|whistl|click|scream|cough|sigh|cry|kicheko|makofi", re.I)


def placements(order, job, sample_rate: int) -> list[dub_mix.Placement]:
    """Where every sound in the dub goes: voices at their windows, the original sound for retained lines and gaps.

    Once the background has been separated it already lies under the whole dub, so a gap plays the original only for a
    sound people make (a laugh, applause) that the separation would have taken with the voices: playing the original
    elsewhere brings the original speech back."""
    separated = stem_paths(order)["background"].exists()
    known = _on_disk([s.audio_path for s in job.segments] + [str(_segments_dir(order) / "x")])
    out = []
    for seg in job.segments:
        if seg.segment_type == "gap":
            if seg.audio_path and (not separated or _PEOPLE_SOUNDS.search(seg.final_text or seg.source_final_text)):
                out.append(dub_mix.Placement(seg.start_ms, seg.audio_path, None, seg.volume_db, bed=True))
        elif seg.retain_original:
            clip = _original_clip(order, seg, sample_rate, known)
            if clip:
                out.append(dub_mix.Placement(seg.slot_start_ms, clip, None, seg.volume_db, bed=True))
        elif seg.audio_path and os.path.normpath(seg.audio_path) in known:
            out.append(dub_mix.Placement(seg.slot_start_ms, seg.audio_path, seg.speaker_id or "?", seg.volume_db))
    return out


def stem_paths(order) -> dict[str, Path]:
    base = Path(order["outdir"])
    return {"mix": base / f"dub_{order['target_lang']}.wav", "voices": base / "kedapp_voices.wav",
            "bed": base / "kedapp_bed.wav", "vocals": base / "kedapp_vocals.wav",
            "background": base / "kedapp_background.wav"}


def video_copy_path(order) -> Path | None:
    """Our own copy of a YouTube video (saved from the editor, or for a burned-caption delivery), if there is one."""
    youtube = order["source_youtube_id"]
    path = Path(order["outdir"]) / "video_cache" / f"{youtube}_video.mp4" if youtube else None
    return path if path and path.exists() else None


def rebuild_mix(order, job) -> list | None:
    """Bring the mixed dub (the file the customer receives) and the two stems the editor plays and can mute up to
    date. Only the stretches an edit changed are mixed again (see kedapp_mixcache). Returns those stretches as
    [start_ms, end_ms] pairs, or None when the whole dub was made again."""
    provider = get_tts(A._current_tts_route(order)[0])
    rate = provider.sample_rate
    total = job.source_duration_ms or max((s.end_ms for s in job.segments), default=0)
    return kedapp_mixcache.remix(order["outdir"], stem_paths(order), rate, total, placements(order, job, rate),
                                 job.bg_regions, job.bg_clean)


def clean_background(order, job, start_ms: int, end_ms: int) -> None:
    """Take the speech that can still be heard out of one stretch of the original sound under the dub."""
    dub_ops.check_clean(start_ms, end_ms)
    path = _segments_dir(order) / f"bgclean_{start_ms}_{end_ms}_{uuid.uuid4().hex[:6]}.wav"
    try:
        separate.clean_window(order["audio_path"], start_ms, end_ms, str(path))
    except separate.SeparationError as exc:
        raise dub_ops.OpError(str(exc)) from exc
    dub_ops.set_cleaned(job, start_ms, end_ms, str(path))


def resynthesize_stale(order, job, level: str, only_speaker: str | None = None, limit: int | None = None) -> list[str]:
    """Speak lines whose audio is out of date (optionally one speaker's, at most `limit`). Returns the ids remade."""
    done = []
    for seg in job.segments:
        if limit is not None and len(done) >= limit:
            break
        if seg.segment_type == "gap" or seg.retain_original or not seg.audio_stale:
            continue
        if only_speaker and (seg.speaker_id or "") != only_speaker:
            continue
        resynthesize(order, job, seg, level)
        done.append(seg.segment_id)
    return done


def markup_problems(seg) -> list[str]:
    """Mistakes in the tags typed into a line, for the editor to see before they resynthesize."""
    return dub_markup.validate(seg.final_text) if re.search(r"[{<]", seg.final_text or "") else []
