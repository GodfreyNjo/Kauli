"""A machine draft of Kikuyu speech, for a person to correct.

No speech-recognition service we use knows Kikuyu, so a Kikuyu order has always started with empty text for a person
to type. Meta's open Omnilingual ASR model (Apache 2.0) lists Kikuyu (kik_Latn), so it can write a first draft
instead. A draft is only a starting point: every line is filled in at a low confidence (so the editor flags it and a
person must listen and correct it), and the customer's recording never leaves our own server, because the model runs
here.

It is off until switched on, and it can never lose an order:
  KAULI_KIKUYU_DRAFT=on            turn it on (also needs the omnilingual-asr package installed)
  KAULI_KIKUYU_DRAFT_MODEL=<card>  which checkpoint (default omniASR_CTC_300M_v2, the smallest, which suits a CPU
    server)
If the package is missing, the model cannot load, or a clip fails, the lines stay empty exactly as before and a note
    says so.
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
from .asr import ManualASR

LANGUAGE_ID = "kik_Latn"
DEFAULT_MODEL = "omniASR_CTC_300M_v2"
DRAFT_CONFIDENCE = 0.3             # low on purpose: below the editor's threshold, so every drafted line is flagged
BATCH = 4
_PIPELINES: dict = {}


def enabled() -> bool:
    """Whether Kikuyu drafts are switched on and the model library is installed."""
    on = os.environ.get("KAULI_KIKUYU_DRAFT", "").strip().lower() in ("1", "on", "true", "yes")
    return on and importlib.util.find_spec("omnilingual_asr") is not None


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
    """Cuts the recording into speech chunks like manual typing does, then asks the model for a draft of each chunk."""
    name = "kikuyu-draft"

    def __init__(self, transcriber=None, **kwargs):
        super().__init__(**kwargs)
        self._transcribe_clips = transcriber or _model_transcribe
        self.notes: list[str] = []
        self.used_name = "manual"

    def transcribe(self, audio_path: str, language: str = "ki"):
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
