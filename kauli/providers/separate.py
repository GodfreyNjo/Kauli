"""Splitting a recording into the voices and everything else (music, applause, street noise).

A dub replaces the speaking voices. Whatever else was in the recording (the music under an interview, a crowd) has to
stay, and the original voices must go. That needs the two apart: this module makes a "vocals" file and a "background"
file from one recording, using the open Demucs model that runs on the server itself (the recording never leaves it).

It is off until switched on, and it can never lose an order:
  KAULI_SEPARATE=on                  turn it on (also needs the `demucs` package installed)
  KAULI_SEPARATE_MODEL=<name>        which Demucs model (default htdemucs)
  KAULI_SEPARATE_MAX_MINUTES=<n>     do not separate a recording longer than this (default 12: memory and CPU)
  KAULI_SEPARATE_THREADS=<n>         processor threads it may use (default 2, so the site stays quick)
When it is off, not installed, too long or fails, the editor works exactly as before, from the original sound, and
says so.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess

import numpy as np

from ..mixer import write_wav_mono

RATE = 44100                         # what the Demucs models work at
OUT_RATE = 24000                     # what the two files are kept at (plenty for a waveform and a mix, and small)
_MODELS: dict = {}


class SeparationError(RuntimeError):
    """It is switched off, not installed, too long, or failed; the message says why in plain words."""


def installed() -> bool:
    return importlib.util.find_spec("demucs") is not None


def enabled() -> bool:
    return os.environ.get("KAULI_SEPARATE", "").strip().lower() in ("1", "on", "true", "yes") and installed()


def limit_seconds() -> float:
    try:
        return float(os.environ.get("KAULI_SEPARATE_MAX_MINUTES", "12")) * 60
    except ValueError:
        return 720.0


def _length(path: str) -> float:
    """The recording's length in seconds, asked of ffprobe (0 when it cannot be told)."""
    proc = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                          capture_output=True, text=True, check=False)
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0


def _decode(path: str, limit: float | None) -> np.ndarray:
    """The recording as stereo float samples at the model's rate, shape (2, samples)."""
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "2", "-ar", str(RATE)]
    if limit:
        cmd += ["-t", str(limit)]
    proc = subprocess.run(cmd + ["-f", "f32le", "-"], capture_output=True, check=False)
    if proc.returncode != 0 or not proc.stdout:
        raise SeparationError("The recording could not be read for separation.")
    return np.frombuffer(proc.stdout, dtype=np.float32).reshape(-1, 2).T.copy()


def _model():
    name = os.environ.get("KAULI_SEPARATE_MODEL", "htdemucs")
    if name not in _MODELS:
        from demucs.pretrained import get_model
        model = get_model(name)
        model.eval()
        _MODELS[name] = model
    return _MODELS[name]


def _run_model(stereo: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(vocals, background), each (2, samples). The model hears the recording at a standard loudness."""
    import torch
    from demucs.apply import apply_model
    threads = torch.get_num_threads()                    # the setting is for the whole process: put it back afterwards
    torch.set_num_threads(int(os.environ.get("KAULI_SEPARATE_THREADS", "2") or 2))
    try:
        model = _model()
        wav = torch.from_numpy(stereo)
        ref = wav.mean(0)
        mean, std = ref.mean(), ref.std().clamp_min(1e-8)
        wav.sub_(mean).div_(std)                         # in place: a long recording is large, so no spare copies
        with torch.no_grad():
            parts = apply_model(model, wav[None], device="cpu", split=True, overlap=0.1, progress=False)[0]
        del wav
        parts.mul_(std).add_(mean)
        names = list(model.sources)
        vocals = parts[names.index("vocals")].clone()
        background = torch.zeros_like(vocals)
        for i, name in enumerate(names):
            if name != "vocals":
                background += parts[i]
        del parts
    finally:
        torch.set_num_threads(threads)
    return vocals.numpy(), background.numpy()


def _mono_small(stereo: np.ndarray) -> np.ndarray:
    from scipy.signal import resample_poly
    mono = stereo.mean(axis=0)
    return np.clip(resample_poly(mono, OUT_RATE, RATE), -1.0, 1.0).astype(np.float32)


def split(src: str, vocals_out: str, background_out: str, max_seconds: float | None = None, runner=None) -> dict:
    """Write the voices of `src` to `vocals_out` and everything else to `background_out` (mono wav files).

    `runner` replaces the model in tests: it takes the stereo samples and returns (vocals, background).
    Raises SeparationError, with a reason fit to show an editor, when it cannot."""
    if runner is None and not enabled():
        raise SeparationError("Voice and music separation is not switched on for this server.")
    if runner is None and max_seconds is None and _length(src) > limit_seconds():
        raise SeparationError(f"This recording is longer than {int(limit_seconds() // 60)} minutes, "
                              "so voice and music were not separated.")
    stereo = _decode(src, max_seconds)
    seconds = stereo.shape[1] / RATE
    try:
        vocals, background = (runner or _run_model)(stereo)
    except SeparationError:
        raise
    except Exception as exc:  # noqa: BLE001 - a model failing must never fail an order
        raise SeparationError(f"Voice and music could not be separated ({str(exc)[:100]}).") from exc
    write_wav_mono(vocals_out, _mono_small(vocals), OUT_RATE)
    write_wav_mono(background_out, _mono_small(background), OUT_RATE)
    return {"seconds": seconds, "rate": OUT_RATE}
