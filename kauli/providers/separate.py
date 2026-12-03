"""Splitting a recording into the voices and everything else (music, applause, street noise).

A dub replaces the speaking voices. Whatever else was in the recording (the music under an interview, a crowd) has to
stay, and the original voices must go. That needs the two apart: this module makes a "vocals" file and a "background"
file from one recording, using the open Demucs model that runs on the server itself (the recording never leaves it).

A recording of any length is taken: it is worked through a few minutes at a time, so a long one takes longer but no
more memory than a short one.

It is off until switched on, and it can never lose an order:
  KAULI_SEPARATE=on                  turn it on (also needs the `demucs` package installed)
  KAULI_SEPARATE_MODEL=<name>        which Demucs model (default htdemucs)
  KAULI_SEPARATE_THREADS=<n>         processor threads it may use (default 2, so the site stays quick)
When it is off, not installed or fails, the editor works exactly as before, from the original sound, and says so.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

RATE = 44100                         # what the Demucs models work at
OUT_RATE = 24000                     # what the two files are kept at (plenty for a waveform and a mix, and small)
CHUNK_S = 240                        # how much of the recording the model holds at once
OVERLAP_S = 4                        # pieces overlap by this and are faded into each other, so no seam is heard
_MODELS: dict = {}


class SeparationError(RuntimeError):
    """It is switched off, not installed, or failed; the message says why in plain words."""


def installed() -> bool:
    return importlib.util.find_spec("demucs") is not None


def enabled() -> bool:
    return os.environ.get("KAULI_SEPARATE", "").strip().lower() in ("1", "on", "true", "yes") and installed()


def _is_mono(path: str) -> bool:
    proc = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                           "-of", "csv=p=0", path], capture_output=True, text=True, check=False)
    return proc.stdout.strip() == "1"


def _decode(path: str, raw: Path, limit: float | None) -> np.ndarray:
    """The recording as stereo float samples at the model's rate, shape (samples, 2). It is decoded to a file and read
    from there as needed, so its length does not decide how much memory is used."""
    # a mono recording is copied to both sides as it is: ffmpeg's own upmix would make it about 3 dB quieter
    both = ["-af", "pan=stereo|c0=c0|c1=c0"] if _is_mono(path) else ["-ac", "2"]
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", path, "-vn", *both, "-ar", str(RATE)]
    if limit:
        cmd += ["-t", str(limit)]
    proc = subprocess.run(cmd + ["-f", "f32le", str(raw)], capture_output=True, check=False)
    if proc.returncode != 0 or not raw.exists() or not raw.stat().st_size:
        raise SeparationError("The recording could not be read for separation.")
    return np.memmap(raw, dtype=np.float32, mode="r").reshape(-1, 2)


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


class _Joined:
    """One output file written a piece at a time. The end of each piece is held back and faded into the start of the
    next."""

    def __init__(self, path: str, overlap: int):
        self.file = wave.open(path, "wb")           # noqa: SIM115 - written a piece at a time; close() ends it
        self.file.setnchannels(1)
        self.file.setsampwidth(2)
        self.file.setframerate(OUT_RATE)
        self.overlap = overlap
        self.tail = np.zeros(0, dtype=np.float32)

    def add(self, piece: np.ndarray, last: bool) -> None:
        n = min(len(self.tail), len(piece))
        if n:
            fade = np.linspace(0.0, 1.0, n, dtype=np.float32)
            piece = piece.copy()
            piece[:n] = self.tail[:n] * (1.0 - fade) + piece[:n] * fade
        keep = 0 if last else min(self.overlap, len(piece))
        ready, self.tail = piece[:len(piece) - keep], piece[len(piece) - keep:]
        self.file.writeframes((np.clip(ready, -1.0, 1.0) * 32767).astype(np.int16).tobytes())

    def close(self) -> None:
        self.file.close()


def split(src: str, vocals_out: str, background_out: str, max_seconds: float | None = None, runner=None) -> dict:
    """Write the voices of `src` to `vocals_out` and everything else to `background_out` (mono wav files).

    `max_seconds` takes only the start of the recording (for trying it out). `runner` replaces the model in tests: it
    takes stereo samples (2, samples) and returns (vocals, background).
    Raises SeparationError, with a reason fit to show an editor, when it cannot."""
    if runner is None and not enabled():
        raise SeparationError("Voice and music separation is not switched on for this server.")
    step, overlap = int(CHUNK_S * RATE), int(OVERLAP_S * RATE)
    with tempfile.TemporaryDirectory(dir=Path(vocals_out).parent) as work:
        samples = _decode(src, Path(work) / "audio.f32", max_seconds)
        total = len(samples)
        outputs = [_Joined(vocals_out, int(OVERLAP_S * OUT_RATE)), _Joined(background_out, int(OVERLAP_S * OUT_RATE))]
        try:
            for begin in range(0, total, step):
                last = begin + step + overlap >= total
                piece = np.array(samples[begin:begin + step + overlap], dtype=np.float32).T
                for output, part in zip(outputs, (runner or _run_model)(piece), strict=True):
                    output.add(_mono_small(part), last)
                if last:
                    break
        except SeparationError:
            raise
        except Exception as exc:  # noqa: BLE001 - a model failing must never fail an order
            raise SeparationError(f"Voice and music could not be separated ({str(exc)[:100]}).") from exc
        finally:
            for output in outputs:
                output.close()
            del samples                                      # let go of the file before its folder is removed
    return {"seconds": total / RATE, "rate": OUT_RATE}


PADDING_S = 3                        # heard either side of a stretch, so the model knows what the music around it is


def clean_window(src: str, start_ms: int, end_ms: int, out_path: str, runner=None) -> None:
    """Write the background of one stretch of `src` with the speech taken out of it as thoroughly as we can: the model
    is run on the stretch, then run again on what it left, which removes most of the speech the first pass let through.
    Raises SeparationError, with a reason fit to show an editor, when it cannot."""
    if runner is None and not enabled():
        raise SeparationError("Voice and music separation is not switched on for this server.")
    begin = max(start_ms / 1000 - PADDING_S, 0.0)
    lead = start_ms / 1000 - begin
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{begin:.3f}", "-t", f"{end_ms / 1000 - begin + PADDING_S:.3f}", "-i", src,
           "-vn", *(["-af", "pan=stereo|c0=c0|c1=c0"] if _is_mono(src) else ["-ac", "2"]),
           "-ar", str(RATE), "-f", "f32le", "-"]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0 or not proc.stdout:
        raise SeparationError("That stretch of the recording could not be read.")
    stereo = np.frombuffer(proc.stdout, dtype=np.float32).reshape(-1, 2).T.copy()
    try:
        for _pass in range(2):
            _vocals, stereo = (runner or _run_model)(stereo.copy())
    except Exception as exc:  # noqa: BLE001 - shown to the editor; the dub is left as it was
        raise SeparationError(f"The speech could not be removed from that stretch ({str(exc)[:100]}).") from exc
    first = int(lead * RATE)
    piece = stereo[:, first:first + int((end_ms - start_ms) / 1000 * RATE)]
    with wave.open(out_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(OUT_RATE)
        w.writeframes((_mono_small(piece) * 32767).astype(np.int16).tobytes())
