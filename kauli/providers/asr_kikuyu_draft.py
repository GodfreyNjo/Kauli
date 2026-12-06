"""A machine draft of Kikuyu speech, for a person to correct.

No speech-recognition service we use knows Kikuyu, so a Kikuyu order has always started with empty text for a person
to type. Two open models can write a first draft instead, on our own server (the customer's recording never leaves it,
and there is no per-minute charge):
  * sunflower (the default): Sunbird's SunflowerASR, Whisper large-v3 trained on 51 African languages (Apache 2.0),
    in its faster-whisper form, which our server already runs. Its card reports 22.6% word and 7.4% character
    errors on Kikuyu (Sunbird's own test set). It hears the whole recording, so lines get real timings.
  * omnilingual: Meta's Omnilingual ASR (Apache 2.0, kik_Latn), one model call per speech chunk. Only its 7B model
    has a published Kikuyu score, and that is too large for a CPU server; the small ones are untested on Kikuyu.
A draft is only a starting point: every line is filled in at a low confidence, so the editor flags it and a person
must listen and correct it.

It is off until switched on, and it can never lose an order:
  KAULI_KIKUYU_DRAFT=on                 turn it on
  KAULI_KIKUYU_ENGINE=sunflower|omnilingual
  KAULI_KIKUYU_SUNFLOWER_DIR=<folder>   the downloaded model (model.bin and its files); default
    webapp/data/models/kikuyu-sunflower, beside the other speech models, so a redeploy keeps it
  KAULI_KIKUYU_DRAFT_MODEL=<card>       the Omnilingual checkpoint (default omniASR_CTC_300M_v2)
If the model is missing or cannot load, or a clip fails, the lines stay empty exactly as before and a note says so.
Measure it on real recordings before relying on it: scripts/kikuyu_draft_eval.py reports the character and word error
    rate.
"""
from __future__ import annotations

import importlib.util
import os
import tempfile
from pathlib import Path

from ..mixer import extract_audio_window
from . import asr as _asr
from .asr import FasterWhisperASR, ManualASR

LANGUAGE_ID = "kik_Latn"
DEFAULT_MODEL = "omniASR_CTC_300M_v2"
ENGINES = ("sunflower", "omnilingual")
# SunflowerASR reuses one of Whisper's language tokens for Kikuyu: its card maps kik to "tk" and warns not to let the
# model guess the language.
SUNFLOWER_LANGUAGE = os.environ.get("KAULI_KIKUYU_WHISPER_LANG", "tk")
DRAFT_CONFIDENCE = 0.3             # low on purpose: below the editor's threshold, so every drafted line is flagged
BATCH = 4
_PIPELINES: dict = {}


def engine() -> str:
    chosen = os.environ.get("KAULI_KIKUYU_ENGINE", "").strip().lower()
    return chosen if chosen in ENGINES else "sunflower"


def sunflower_dir() -> Path:
    custom = os.environ.get("KAULI_KIKUYU_SUNFLOWER_DIR", "").strip()
    return Path(custom) if custom else Path(FasterWhisperASR.model_root()).parent / "kikuyu-sunflower"


def ready(name: str) -> bool:
    """Whether an engine's model and library are on this server."""
    if name == "sunflower":
        return (sunflower_dir() / "model.bin").is_file() and importlib.util.find_spec("faster_whisper") is not None
    return importlib.util.find_spec("omnilingual_asr") is not None


def enabled() -> bool:
    """Whether Kikuyu drafts are switched on and the chosen engine's model is installed."""
    on = os.environ.get("KAULI_KIKUYU_DRAFT", "").strip().lower() in ("1", "on", "true", "yes")
    return on and ready(engine())


def asr_name() -> str:
    """The provider a Kikuyu order is given: the drafting one when it is on, otherwise plain manual typing."""
    return "kikuyu-draft" if enabled() else "manual"


def _pipeline():
    """The loaded model, kept for the life of the process (loading takes a while and uses a few GB)."""
    card = os.environ.get("KAULI_KIKUYU_DRAFT_MODEL", DEFAULT_MODEL)
    if card not in _PIPELINES:
        from omnilingual_asr.models.inference.pipeline import ASRInferencePipeline
        _PIPELINES[card] = ASRInferencePipeline(model_card=card)
    return _PIPELINES[card]


def _model_transcribe(clips: list[str]) -> list[str]:
    return list(_pipeline().transcribe(clips, lang=[LANGUAGE_ID] * len(clips), batch_size=BATCH))


class KikuyuDraftASR(ManualASR):
    """Writes a draft of a Kikuyu recording for a person to correct. Sunflower hears the whole recording; Omnilingual is
    given the speech chunks manual typing would use, one at a time."""
    name = "kikuyu-draft"

    def __init__(self, transcriber=None, whisper=None, engine_name: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self._transcribe_clips = transcriber or _model_transcribe
        self._whisper = whisper
        self.engine = engine_name or ("omnilingual" if transcriber else "sunflower" if whisper else engine())
        self.notes: list[str] = []
        self.used_name = "manual"

    def transcribe(self, audio_path: str, language: str = "ki"):
        if self.engine == "sunflower":
            heard = self._sunflower(audio_path, language)
            if heard:
                return heard
            if heard is not None:                                    # the model heard nothing: hand over chunks to type
                self.notes.append("The draft model heard no speech; the text is typed from scratch.")
            return super().transcribe(audio_path, language)
        segments = super().transcribe(audio_path, language)
        try:
            drafts = self._draft(audio_path, segments)
        except Exception as exc:  # noqa: BLE001 - a draft failing must never fail the order
            self.notes.append(f"No machine draft was made ({str(exc)[:120]}); the text is typed from scratch.")
            return segments
        filled = 0
        for seg, text in zip(segments, drafts, strict=False):
            if text and text.strip():
                seg.source_transcript, seg.source_confidence = text.strip(), DRAFT_CONFIDENCE
                filled += 1
        if filled:
            self.used_name = self.name
            self.notes.append(f"A machine draft was filled in for {filled} of {len(segments)} lines. "
                              "Every line must be corrected by listening.")
        return segments

    def _sunflower(self, audio_path: str, language: str):
        """The whole recording heard by SunflowerASR, as lines with their timings, every one flagged for correction.
        None when the model failed (the lines are then typed from scratch); [] when it heard nothing."""
        try:
            whisper = self._whisper or FasterWhisperASR(model_size=str(sunflower_dir()))
            segments = whisper.transcribe(audio_path, language=SUNFLOWER_LANGUAGE)
        except Exception as exc:  # noqa: BLE001 - a draft failing must never fail the order
            self.notes.append(f"No machine draft was made ({str(exc)[:120]}); the text is typed from scratch.")
            return None
        lines = [s for s in segments if (s.source_transcript or "").strip()]
        for i, seg in enumerate(lines):
            seg.index, seg.segment_id, seg.source_language = i, f"seg_{i + 1:04d}", language
            seg.source_confidence = min(seg.source_confidence, DRAFT_CONFIDENCE)
        if lines:
            self.used_name = self.name
            self.notes.append(f"A machine draft was written for {len(lines)} lines. "
                              "Every line must be corrected by listening.")
        return lines

    def _draft(self, audio_path: str, segments) -> list[str]:
        """The model's text for each chunk, in order (an empty string where a chunk could not be read)."""
        out: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            clips = []
            for seg in segments:
                clip = Path(tmp) / f"{seg.segment_id}.wav"
                made = extract_audio_window(audio_path, seg.start_ms, seg.end_ms, str(clip), 16000)
                clips.append(str(clip) if made else "")
            real = [c for c in clips if c]
            texts = iter(self._transcribe_clips(real) if real else [])
            for clip in clips:
                out.append(next(texts, "") if clip else "")
        return out


def _edit_distance(a: list, b: list) -> int:
    """The fewest insertions, deletions and substitutions that turn one list into the other."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def error_rates(reference: str, hypothesis: str) -> dict:
    """Character and word error rates of a draft against the correct text (0 is perfect, 1 is every unit wrong)."""
    ref, hyp = " ".join(reference.lower().split()), " ".join(hypothesis.lower().split())
    return {"cer": _edit_distance(list(ref), list(hyp)) / max(len(ref), 1),
            "wer": _edit_distance(ref.split(), hyp.split()) / max(len(ref.split()), 1)}


# registered here so get_asr("kikuyu-draft") works wherever this module is loaded
_asr._REGISTRY["kikuyu-draft"] = KikuyuDraftASR
