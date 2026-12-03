"""Hearing a voice before it is given to a speaker.

A ready-made ElevenLabs voice has a sample ElevenLabs publishes, which costs nothing. A refined or cloned voice has to
speak to be heard, so it says one of the speaker's own lines (a few characters of the plan, kept so that hearing it
again is free). Our own and Azure voices speak the same line.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from kauli import dub_markup, dub_ops
from kauli.providers import get_tts
from kauli.providers.tts import ElevenLabsTTS

from . import kedapp_voices

A = None
SAMPLE = "Hello. This is how this voice sounds in your dub."
_STOCK_HOSTS = ("https://storage.googleapis.com/", "https://api.elevenlabs.io/")
_STOCK: dict[str, bytes] = {}
MAX_STOCK_BYTES = 3_000_000


def register(app_module) -> None:
    global A
    A = app_module


def sample_line(job, speaker_id: str) -> str:
    """One of the speaker's own dubbed lines, short enough to be quick and long enough to judge by."""
    from . import kedapp_render
    for seg in job.segments:
        if seg.segment_type != "gap" and (seg.speaker_id or "SPEAKER") == speaker_id:
            said = dub_markup.spoken_text(kedapp_render.spoken_words(seg))
            if 25 <= len(said) <= 140:
                return said
    return SAMPLE


def _stock(voice_id: str) -> bytes | None:
    """The published sample of a ready-made voice, when there is one."""
    voice = next((v for v in A._premium_voices() if v["id"] == voice_id), None)
    url = str((voice or {}).get("preview") or "")
    if not url.startswith(_STOCK_HOSTS):
        return None
    if voice_id not in _STOCK:
        try:
            reply = httpx.get(url, timeout=15.0, follow_redirects=False)
        except httpx.HTTPError:
            return None
        if reply.status_code != 200 or len(reply.content) > MAX_STOCK_BYTES:
            return None
        _STOCK[voice_id] = reply.content
    return _STOCK[voice_id]


def _provider(order, job, level: str, speaker_id: str, kind: str, key: str, tuning: dict, text: str):
    """(provider, voice id) that will speak the preview, after the same checks as giving the speaker that voice."""
    if kind == "elevenlabs":
        own = job.speaker_clones.get(speaker_id) == key
        if not (own or kedapp_voices.valid_choice(key)):
            raise dub_ops.OpError("That voice is not available on this job.")
        why = kedapp_voices.problem(order, level, len(text))
        if why:
            raise dub_ops.OpError(why)
        provider = ElevenLabsTTS(default_voice=key, language=order["target_lang"])
        provider.voice_settings = tuning
        return provider, key
    if kind == "piper" and key in A.PIPER_VOICES:
        return get_tts("piper", order["target_lang"]), str(A.PROJECT_ROOT / A.PIPER_VOICES[key]["path"])
    if kind == "azure" and key in A._AZURE_VOICE_LABELS:
        return get_tts("azure", order["target_lang"]), key
    raise dub_ops.OpError("That voice is not available on this job.")


def preview(order, job, level: str, speaker_id: str, kind: str, key: str, tuning: dict) -> tuple[bytes, str]:
    """(audio, media type) of how `key` sounds, with the refinement `tuning` for ElevenLabs voices."""
    if kind == "elevenlabs" and not tuning and job.speaker_clones.get(speaker_id) != key:
        stock = _stock(key)
        if stock:
            return stock, "audio/mpeg"
    text = sample_line(job, speaker_id)
    made_from = f"{kind}|{key}|{sorted(tuning.items())}|{text}"
    path = Path(order["outdir"]) / "previews" / f"{hashlib.sha1(made_from.encode('utf-8')).hexdigest()[:20]}.wav"
    if not path.exists():
        provider, voice = _provider(order, job, level, speaker_id, kind, key, tuning, text)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            provider.synthesize(text, str(path), voice_id=voice)
        except Exception as exc:  # noqa: BLE001 - shown to the editor
            path.unlink(missing_ok=True)
            raise dub_ops.OpError(f"The voice could not be played ({str(exc)[:120]}).") from exc
    return path.read_bytes(), "audio/wav"
