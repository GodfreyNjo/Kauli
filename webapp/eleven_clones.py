"""ElevenLabs voice clones made for one dub, and their removal.

A clone is only ever made from the customer's own recording, for the dub they ordered, and only when they gave their
consent for voice cloning when they ordered (see kedapp_voices.can_clone). Because it is a copy of a person's voice,
it is deleted from ElevenLabs as soon as the dub is delivered (dub_flow.release_clones), and a replaced clone is
deleted at once. Nothing else in Kauli creates or keeps a clone.
"""
from __future__ import annotations

import os
from pathlib import Path

import httpx

API = "https://api.elevenlabs.io"


class CloneError(RuntimeError):
    """ElevenLabs refused or failed; the message is safe to show the editor."""


def _headers() -> dict:
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise CloneError("ElevenLabs is not switched on for this server.")
    return {"xi-api-key": key}


def create(name: str, sample: Path) -> str:
    """Make a voice from a clean sample of the speaker. Returns the new voice id."""
    with open(sample, "rb") as fh:
        resp = httpx.post(f"{API}/v1/voices/add", headers=_headers(), timeout=120.0,
                          data={"name": name, "remove_background_noise": "true"},
                          files=[("files", (sample.name, fh, "audio/wav"))])
    if resp.status_code != 200:
        raise CloneError(f"ElevenLabs could not clone the voice ({resp.status_code}).")
    voice_id = (resp.json() or {}).get("voice_id")
    if not voice_id:
        raise CloneError("ElevenLabs returned no voice.")
    return str(voice_id)


def delete(voice_id: str) -> bool:
    """Remove a clone from ElevenLabs. Never raises (clean-up must not stop an order); returns False on failure."""
    try:
        return httpx.delete(f"{API}/v1/voices/{voice_id}", headers=_headers(), timeout=30.0).status_code == 200
    except (CloneError, httpx.HTTPError):
        return False
