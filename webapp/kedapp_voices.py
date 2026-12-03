"""Which voice speaks a line in KeDApp, and when ElevenLabs is used.

Most dubs are spoken by the order's own voice (Piper, Azure or whatever the order was made with). ElevenLabs is used
where it is needed: for a speaker an editor has given an ElevenLabs voice, for a line with an emotion tag (only
ElevenLabs can act one), and for orders that were bought with the premium voice. It is limited to Premium jobs and
premium-voice orders because every line costs ElevenLabs characters, and each line is checked against the credits left
before it is spoken. When ElevenLabs cannot be used, a line on a standard order is spoken by the standard voice and
the editor is told; a line on a premium-voice order is refused, so a customer who paid for a premium voice never
silently gets another one.

A speaker can be given a ready-made ElevenLabs voice by hand, or the system picks the one that fits them best (their
gender as they sound, the language dubbed into, a speaking style that suits a dub; see kauli/voice_match.py). Cloning a
speaker's own voice is only done with the customer's consent for voice cloning, and the clone is deleted at delivery.
"""
from __future__ import annotations

import copy
import os
import re
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from pathlib import Path

from kauli import dub_levels, dub_markup, dub_ops, speaker_gender, voice_match
from kauli.pipeline import resolve_voice_for_segment
from kauli.providers import get_tts
from kauli.providers.tts import ElevenLabsTTS

from . import db, eleven_clones

A = None
PREFIX = "elevenlabs:"
EMOTION_MODEL = "eleven_v3"          # the ElevenLabs model that understands audio tags such as [softly]
_VOICE_ID = re.compile(r"[A-Za-z0-9]{10,40}")


def register(app_module) -> None:
    global A
    A = app_module


@dataclass
class Route:
    """The provider and voice that will speak one line, and anything the editor should be told."""
    provider: object
    voice: str | None
    notices: list[str] = field(default_factory=list)


def allowed(order, level: str) -> bool:
    """ElevenLabs is for Premium jobs and for orders bought with the premium voice."""
    return level == "premium" or order["tts"] == "elevenlabs" or db.order_has_addon(order, "premium_voice")


# what an editor may refine in an ElevenLabs voice: (lowest, highest, usual)
TUNING = {"stability": (0.0, 1.0, 0.5), "similarity_boost": (0.0, 1.0, 0.75), "style": (0.0, 1.0, 0.0),
          "speed": (0.7, 1.2, 1.0)}


def clean_tuning(values) -> dict[str, float]:
    """The refinements that are known, in range and different from the usual."""
    out = {}
    for name, (low, high, usual) in TUNING.items():
        try:
            value = round(min(high, max(low, float((values or {})[name]))), 2)
        except (KeyError, TypeError, ValueError):
            continue
        if value != usual:
            out[name] = value
    return out


def tune(job, speaker_id: str, values) -> None:
    chosen = clean_tuning(values)
    if chosen:
        job.speaker_voice_tuning[speaker_id] = chosen
    else:
        job.speaker_voice_tuning.pop(speaker_id, None)


def may_act(order, level: str) -> bool:
    """Whether directions to the voice are performed: on Premium jobs, and on orders bought with ElevenLabs' voice."""
    return dub_levels.allows(level, "emotion") or order["tts"] == "elevenlabs"


def performed(order, level: str, provider, text: str):
    """(provider, text) for a voice given one line in one piece: directions become the tags it acts, on the model that
    understands them (a copy of the provider, so the next line is not changed too), and are dropped otherwise."""
    plan = dub_markup.plan(text, provider.name, may_act(order, level))
    if plan.emotions:
        provider = copy.copy(provider)
        provider.model = os.environ.get("ELEVENLABS_MODEL_EMOTION", EMOTION_MODEL)
    return provider, " ".join(chunk for chunk, _pause in plan.chunks)


def voice_of(job, speaker_id: str | None) -> str | None:
    """The ElevenLabs voice id an editor gave this speaker, if any."""
    name = job.speaker_voice_names.get(speaker_id or "SPEAKER", "")      # no speaker labels: the one speaker
    return name[len(PREFIX):] if name.startswith(PREFIX) else None


def default_voice(order) -> str | None:
    """The voice a premium-voice order was bought with, else the server's default."""
    chosen = order["dub_voice"] or ""
    return chosen[len(PREFIX):] if chosen.startswith(PREFIX) else os.environ.get("ELEVENLABS_DEFAULT_VOICE")


def problem(order, level: str, chars: int) -> str | None:
    """Why ElevenLabs cannot speak this line now, or None when it can."""
    if not allowed(order, level):
        return "ElevenLabs voices are for Premium jobs."
    if not A._elevenlabs_configured():
        return "ElevenLabs is not switched on for this server."
    if order["target_lang"] not in A._studio_languages():
        return "ElevenLabs does not speak this language."
    if os.environ.get("ELEVENLABS_ALLOW_OVERAGE") == "1":
        return None
    remaining = A._elevenlabs_remaining_chars()
    if remaining is None or remaining < chars:
        return "ElevenLabs has no credits left for this line."
    return None


def route(order, job, seg, level: str, text: str) -> Route:
    """Choose who speaks this line: ElevenLabs where it is needed and possible, otherwise the order's own voice."""
    base_name, base_voice = A._current_tts_route(order)
    picked = voice_of(job, seg.speaker_id) if allowed(order, level) else None
    acts = may_act(order, level) and "{e:" in text
    if base_name == "elevenlabs" or picked or acts:
        why = problem(order, level, len(text))
        if why is None:
            voice = picked or default_voice(order)
            provider = ElevenLabsTTS(default_voice=voice, language=order["target_lang"])
            provider.voice_settings = job.speaker_voice_tuning.get(seg.speaker_id or "SPEAKER", {})
            if acts:
                provider.model = os.environ.get("ELEVENLABS_MODEL_EMOTION", EMOTION_MODEL)
            return Route(provider, voice)
        if base_name == "elevenlabs":
            raise dub_ops.OpError(f"{why} It was bought with a premium voice, so no other voice speaks it.")
    provider = get_tts(base_name, order["target_lang"])
    notes = [f"{why} This line used the standard voice."] if (picked or acts) and why else []
    return Route(provider, resolve_voice_for_segment(job, seg, base_voice, provider.name), notes)


def options(order, level: str) -> list[dict]:
    """The ElevenLabs voices the speakers manager can offer for this job (premade voices only)."""
    if not allowed(order, level) or not A._elevenlabs_configured() or order["target_lang"] not in A._studio_languages():
        return []
    return [{"kind": "elevenlabs", "key": v["id"], "label": _name(v)} for v in A._premium_voices()]


def _name(voice: dict) -> str:
    detail = f", {voice['description']}" if voice["description"] else ""
    return f"{voice['name']} (ElevenLabs{detail})"


def label(voice_name: str) -> str:
    """A speaker's ElevenLabs voice as a person-readable name."""
    vid = voice_name[len(PREFIX):]
    found = next((v for v in A._premium_voices() if v["id"] == vid), None)
    return f"{found['name']} (ElevenLabs)" if found else "ElevenLabs voice"


MIN_SAMPLE_MS, MAX_SAMPLE_MS = 10_000, 60_000


def can_clone(order, level: str) -> bool:
    """A clone of a speaker's voice needs the customer's own consent for voice cloning, given when they ordered."""
    return bool(order["voice_clone_consent_given_at"]) and allowed(order, level) and A._elevenlabs_configured()


def _sample(order, job, speaker_id: str):
    """A clean stretch of this speaker's own voice for a clone: from the separated voices when we have them (no music
    underneath), the lines the editor flagged as the clearest first, then their longest."""
    import numpy as np

    from kauli.mixer import extract_audio_window, read_wav_mono, write_wav_mono
    vocals = Path(order["outdir"]) / "kedapp_vocals.wav"
    source = str(vocals) if vocals.exists() else order["audio_path"]
    own = sorted((s for s in job.segments if s.segment_type != "gap" and (s.speaker_id or "SPEAKER") == speaker_id),
                 key=lambda s: (not s.editor_flag, -s.duration_ms))
    pieces, total = [], 0
    for seg in own:
        if total >= MAX_SAMPLE_MS:
            break
        clip = Path(order["outdir"]) / f"clone_{seg.segment_id}.wav"
        if extract_audio_window(source, seg.start_ms, seg.end_ms, str(clip), 24000):
            pieces.append(read_wav_mono(str(clip))[0])
            total += seg.duration_ms
        clip.unlink(missing_ok=True)
    if total < MIN_SAMPLE_MS:
        raise dub_ops.OpError("There is not enough clear speech from this speaker to clone the voice (10 seconds).")
    path = Path(order["outdir"]) / f"clone_sample_{speaker_id}.wav"
    write_wav_mono(str(path), np.concatenate(pieces), 24000)
    return path


def clone_speaker(order, job, speaker_id: str, level: str) -> str:
    """Make (or remake) this speaker's cloned voice and give it to them. The old clone, if any, is deleted at once."""
    if not can_clone(order, level):
        raise dub_ops.OpError("Cloning needs the customer's consent for voice cloning, which this order does not have.")
    sample = _sample(order, job, speaker_id)
    try:
        voice_id = eleven_clones.create(f"Kauli {order['id'][:8]} {speaker_id}", sample)
    except eleven_clones.CloneError as exc:
        raise dub_ops.OpError(str(exc)) from exc
    finally:
        sample.unlink(missing_ok=True)
    previous = job.speaker_clones.get(speaker_id)
    if previous:
        eleven_clones.delete(previous)
    job.speaker_clones[speaker_id] = voice_id
    job.speaker_voice_names[speaker_id] = PREFIX + voice_id
    return voice_id


def _speakers(job) -> list[str]:
    return sorted({s.speaker_id or "SPEAKER" for s in job.segments if s.segment_type != "gap"})


def clone_all(order, job, level: str) -> list[str]:
    """Clone every speaker's voice that has enough clear speech. Returns a line for each one that could not be."""
    notes = []
    for speaker in _speakers(job):
        try:
            clone_speaker(order, job, speaker, level)
        except dub_ops.OpError as exc:
            notes.append(f"{speaker} was not cloned: {exc}")
    return notes


def _traits(order, job, speaker_ids: list[str]) -> list[dict]:
    """How each speaker sounds, read from the recording (their separated voice when we have it)."""
    speech = [s for s in job.segments if s.segment_type != "gap"]
    view = SimpleNamespace(segments=[replace(s, speaker_id=s.speaker_id or "SPEAKER") for s in speech])
    vocals = Path(order["outdir"]) / "kedapp_vocals.wav"
    try:
        pitches = speaker_gender.estimate_speaker_pitches(view, str(vocals if vocals.exists() else order["audio_path"]))
    except (OSError, ValueError):
        pitches = {}
    out = []
    for sid in speaker_ids:
        theirs = [s for s in speech if (s.speaker_id or "SPEAKER") == sid]
        seconds = sum(s.duration_ms for s in theirs) / 1000
        letters = sum(len(s.source_final_text) for s in theirs)
        gender = speaker_gender.classify_gender(pitches.get(sid))
        out.append({"id": sid, "name": job.speaker_display_names.get(sid, ""), "lines": len(theirs),
                    "pitch": pitches.get(sid), "gender": None if gender == "unknown" else gender,
                    "pace": letters / seconds if seconds else None})
    return out


def _gender_in(label: str) -> str:
    """The gender a voice's own label states ("Amy - US English (female)"), or ""."""
    found = re.search(r"\b(female|male)\b", label.lower())
    return found.group(1) if found else ""


def available(order, job, level: str) -> tuple[str, list[dict], str]:
    """The best voices this order can really use: (kind, voices, a note when the premium ones are not available)."""
    chars = sum(len(s.final_text) for s in job.segments if s.segment_type != "gap" and not s.retain_original)
    why = problem(order, level, chars)
    if why is None:
        premium = A._premium_voices()
        if premium:
            return "elevenlabs", premium, ""
        why = "ElevenLabs' voices could not be listed just now."
    if order["tts"] == "azure":
        voices = [{"id": key, "name": label, "gender": _gender_in(label)}
                  for key, label in A._AZURE_VOICE_LABELS.items()]
        return "azure", voices, why
    voices = [{"id": key, "name": info["label"], "gender": _gender_in(info["label"])}
              for key, info in A.PIPER_VOICES.items() if (A.PROJECT_ROOT / info["path"]).exists()]
    return "piper", voices, why


def assign(order, job, level: str, speaker_id: str, kind: str, key: str) -> None:
    """Give a speaker a voice. The choice replaces any other kind of voice they had."""
    if kind == "elevenlabs" and allowed(order, level) and valid_choice(key):
        job.speaker_voice_names[speaker_id] = PREFIX + key
        job.speaker_voices.pop(speaker_id, None)
    elif kind == "piper" and key in A.PIPER_VOICES and (A.PROJECT_ROOT / A.PIPER_VOICES[key]["path"]).exists():
        job.speaker_voices[speaker_id] = str(A.PROJECT_ROOT / A.PIPER_VOICES[key]["path"])
        job.speaker_voice_names.pop(speaker_id, None)
    elif kind == "azure" and key in A._AZURE_VOICE_LABELS:
        job.speaker_voice_names[speaker_id] = key
        job.speaker_voices.pop(speaker_id, None)
    else:
        raise dub_ops.OpError("That voice is not available on this job.")


def current_choice(job, speaker_id: str) -> str:
    """The voice a speaker has now, as "kind:key", or "" for the order's default voice."""
    named = job.speaker_voice_names.get(speaker_id, "")
    if named.startswith(PREFIX):
        return named
    if named:
        return f"azure:{named}"
    path = job.speaker_voices.get(speaker_id, "")
    found = next((k for k, info in A.PIPER_VOICES.items() if path and path.endswith(info["path"])), "")
    return f"piper:{found}" if found else ""


def recommendations(order, job, level: str) -> dict:
    """Kauli's voice recommendation for every speaker of this job. A cloned voice is the speaker's own, so it is
    never recommended away."""
    kind, voices, note = available(order, job, level)
    speakers = [s for s in _speakers(job) if s not in job.speaker_clones]
    names = {v["id"]: v["name"] for v in voices}
    items = []
    for pick in voice_match.recommend(_traits(order, job, speakers), voices, order["target_lang"]):
        sid = pick["speaker"]
        items.append({"speaker": sid, "name": job.speaker_display_names.get(sid, ""), "kind": kind,
                      "key": pick["voice"], "voice": names[pick["voice"]], "reason": pick["reason"],
                      "changes": current_choice(job, sid) != f"{kind}:{pick['voice']}"})
    if len(voices) < 2 and not note:
        note = "Only one voice is available for this language."
    return {"kind": kind, "items": items, "note": note, "cloned": sorted(job.speaker_clones)}


def assign_best_voices(order, job) -> list[str]:
    """Give each speaker with no ElevenLabs voice yet the ready-made one Kauli recommends. Returns what was done."""
    voices = A._premium_voices()
    needing = [s for s in _speakers(job) if not voice_of(job, s)]
    if not needing:
        return []
    if not voices:
        return ["ElevenLabs' voices could not be listed, so the default voice is used."]
    names = {v["id"]: v["name"] for v in voices}
    done = []
    for pick in voice_match.recommend(_traits(order, job, needing), voices, order["target_lang"]):
        job.speaker_voice_names[pick["speaker"]] = PREFIX + pick["voice"]
        done.append(f"{pick['speaker']} speaks as {names[pick['voice']]}.")
    return done


def valid_choice(key: str) -> bool:
    """Whether a voice id is one of the premade voices on offer."""
    return bool(_VOICE_ID.fullmatch(key or "")) and any(v["id"] == key for v in A._premium_voices())
