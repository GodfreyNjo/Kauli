"""TTS providers.

Cost note that drives the whole product sequencing:
  sw -> en  : output is English. Piper is free, local, and good. Cost = 0.
  en -> sw  : Amazon Polly has NO Swahili voice. You need Azure
              (sw-KE-ZuriNeural / sw-KE-RafikiNeural) or Google Cloud TTS.
That's why we ship sw->en first.

Real, confirmed gap this stretch: webapp/app.py's create_order hard-codes
tts="piper" for every full-dub order regardless of target_lang - so
every en->sw dub today is actually read by an ENGLISH Piper voice
attempting Swahili text, not real Swahili speech at all. Two real
Swahili options were researched, not just assumed:
  - Piper does have a real Swahili voice (sw_CD-lanfrica) - but its
    underlying training dataset's own commercial-use terms couldn't be
    confirmed (lanfrica.com's page didn't state them), so it's not
    something to route real paying orders to without that answered.
  - Meta's MMS-TTS (facebook/mms-tts-swa, see MMSTTS below) is real,
    free, and produces genuine Swahili speech - but ships under
    CC-BY-NC 4.0, explicitly non-commercial (confirmed via Hugging
    Face's own model card). Built as an evaluation-only provider,
    deliberately not wired into any real order.
The one CONFIRMED commercially-safe real Swahili voice is Azure's
sw-KE-ZuriNeural/RafikiNeural (AzureTTS below) - already fully built,
just needs AZURE_SPEECH_KEY/AZURE_SPEECH_REGION set to actually ship.
"""
from __future__ import annotations

import os
import wave
from pathlib import Path


class TTSProvider:
    name = "base"
    sample_rate = 22050

    def synthesize(self, text: str, out_path: str, voice_id: str | None = None,
                   rate: float = 1.0) -> int:
        """Write audio to out_path. Return rendered duration in ms."""
        raise NotImplementedError


class StubTTS(TTSProvider):
    """Writes silence of the estimated length. Lets you test timing, mixing and
    subtitle alignment with zero models installed."""
    name = "stub"

    def synthesize(self, text: str, out_path: str, voice_id=None, rate: float = 1.0) -> int:
        from ..timing import estimate_duration_ms
        dur_ms = int(estimate_duration_ms(text, "en") / max(rate, 0.1))
        n = int(self.sample_rate * dur_ms / 1000)
        with wave.open(out_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sample_rate)
            w.writeframes(b"\x00\x00" * n)
        return dur_ms


class PiperTTS(TTSProvider):
    """Free, local, offline, CPU-only. Download a voice once:
       https://github.com/rhasspy/piper  (e.g. en_GB-alba-medium)
    Put the .onnx and .onnx.json in ./data/voices/ and pass the path as voice_id.
    """
    name = "piper"
    sample_rate = 22050

    def __init__(self, voice_path: str | None = None):
        self.voice_path = voice_path or os.getenv("KAULI_PIPER_VOICE")
        self._voice = None

    def _load(self, voice_id: str | None):
        path = voice_id or self.voice_path
        if not path:
            raise RuntimeError("No Piper voice configured. Set KAULI_PIPER_VOICE.")
        if self._voice is None:
            from piper.voice import PiperVoice
            self._voice = PiperVoice.load(path)
        return self._voice

    def synthesize(self, text: str, out_path: str, voice_id=None, rate: float = 1.0) -> int:
        # piper-tts >=1.7 returns an iterable of AudioChunk instead of writing
        # straight into a wave.Wave_write (that was the <1.7 API this was
        # originally written against).
        from piper.config import SynthesisConfig

        voice = self._load(voice_id)
        syn_config = SynthesisConfig(length_scale=1.0 / max(rate, 0.1))
        chunks = list(voice.synthesize(text, syn_config=syn_config))

        first = chunks[0] if chunks else None
        sr = first.sample_rate if first else self.sample_rate
        sw = first.sample_width if first else 2
        ch = first.sample_channels if first else 1

        with wave.open(out_path, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(sw)
            w.setframerate(sr)
            for c in chunks:
                w.writeframes(c.audio_int16_bytes)

        with wave.open(out_path, "rb") as w:
            return int(w.getnframes() / w.getframerate() * 1000)


class AzureTTS(TTSProvider):
    """Needed for the en->sw direction. Voices: sw-KE-ZuriNeural (f),
    sw-KE-RafikiNeural (m). Set AZURE_SPEECH_KEY and AZURE_SPEECH_REGION.
    Verify current pricing and the free-tier allowance before you rely on it."""
    name = "azure"
    sample_rate = 24000
    # the voice and locale it speaks in, by the language of the dub (Swahili is what it was built for; English is the fallback for Piper)
    LANGUAGES = {"sw": ("sw-KE", "sw-KE-ZuriNeural"), "en": ("en-US", "en-US-JennyNeural")}

    def __init__(self, default_voice: str | None = None, language: str = "sw"):
        self.locale, voice = self.LANGUAGES.get(language, self.LANGUAGES["sw"])
        self.default_voice = default_voice or voice

    def synthesize(self, text: str, out_path: str, voice_id=None, rate: float = 1.0) -> int:
        import azure.cognitiveservices.speech as speechsdk
        cfg = speechsdk.SpeechConfig(subscription=os.environ["AZURE_SPEECH_KEY"],
                                     region=os.environ["AZURE_SPEECH_REGION"])
        cfg.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm)
        voice = voice_id or self.default_voice
        pct = int(round((rate - 1.0) * 100))
        ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
                f'xml:lang="{self.locale}"><voice name="{voice}">'
                f'<prosody rate="{pct:+d}%">{text}</prosody></voice></speak>')
        out = speechsdk.audio.AudioOutputConfig(filename=out_path)
        synth = speechsdk.SpeechSynthesizer(speech_config=cfg, audio_config=out)
        result = synth.speak_ssml_async(ssml).get()
        if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
            # Real bug this fixes: `result.reason` alone is just an enum name
            # ("ResultReason.Canceled") with zero information about WHY - a
            # bad/expired key, a rate-limit/quota hit, and a network blip all
            # log identically without this. CancellationDetails carries the
            # actual reason (Error vs a clean stop) and, for a real error,
            # Azure's own error_details string (e.g. "WebSocket upgrade
            # failed... 429" for a rate limit) - exactly what's needed to
            # tell "your key is wrong" apart from "you're calling this too
            # fast for the free tier" apart from "Azure had a blip, retry".
            detail = ""
            if result.reason == speechsdk.ResultReason.Canceled:
                cancellation = speechsdk.CancellationDetails.from_result(result)
                detail = f" ({cancellation.reason}: {cancellation.error_details})"
            raise RuntimeError(f"Azure TTS failed: {result.reason}{detail}")
        with wave.open(out_path, "rb") as w:
            return int(w.getnframes() / w.getframerate() * 1000)


class ElevenLabsTTS(TTSProvider):
    """Premium AI voices from ElevenLabs, over their REST API (no SDK).

    PREMADE voices only: Kauli never clones a real person's voice through this
    provider (cloning has its own consent-gated path, see XTTSCloneTTS).
    Set ELEVENLABS_API_KEY. The model is chosen by target language because only
    ElevenLabs' newer v3/v4 models speak Swahili; the older multilingual v2 does
    not, and no model supports Kikuyu - so this is only ever used for English
    and Swahili dubs (enforced where the order is created).

    Asks for raw 24 kHz 16-bit PCM and wraps it in a WAV, so it drops into the
    same pipeline as AzureTTS (also 24 kHz)."""
    name = "elevenlabs"
    sample_rate = 24000
    API = "https://api.elevenlabs.io"
    # characters one request may carry, per ElevenLabs' model documentation
    CHAR_LIMITS = {"eleven_v3": 5000, "eleven_v4": 10000, "eleven_multilingual_v2": 10000, "eleven_flash_v2_5": 40000}

    def __init__(self, default_voice: str | None = None, language: str = "en"):
        self.default_voice = default_voice
        self.language = language or "en"
        self.voice_settings: dict = {}                 # an editor's refinement of the voice (stability, style, speed)
        self.model = (os.getenv("ELEVENLABS_MODEL_SW", "eleven_v3") if self.language == "sw"
                      else os.getenv("ELEVENLABS_MODEL_EN", "eleven_multilingual_v2"))

    @staticmethod
    def _split(text: str, limit: int) -> list[str]:
        """Pieces under the per-request limit, cut on sentence ends where possible."""
        text = text.strip()
        pieces = []
        while len(text) > limit:
            cut = max(text.rfind(". ", 0, limit), text.rfind("? ", 0, limit), text.rfind("! ", 0, limit))
            cut = cut + 1 if cut > limit // 2 else (text.rfind(" ", 0, limit) if text.rfind(" ", 0, limit) > 0 else limit)
            pieces.append(text[:cut].strip())
            text = text[cut:].strip()
        if text:
            pieces.append(text)
        return pieces

    @staticmethod
    def _explain(resp) -> str:
        try:
            detail = resp.json().get("detail")
            detail = detail.get("message") if isinstance(detail, dict) else detail
        except Exception:
            detail = None
        meaning = {401: "the API key was rejected or the plan has no credits left",
                   402: "the plan does not include this voice or request",
                   429: "too many requests or concurrent generations - slow down"}.get(resp.status_code, "request refused")
        return f"ElevenLabs {resp.status_code}: {meaning}" + (f" ({str(detail)[:160]})" if detail else "")

    def synthesize(self, text: str, out_path: str, voice_id=None, rate: float = 1.0) -> int:
        import re
        import httpx
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key:
            raise RuntimeError("ELEVENLABS_API_KEY is not set")
        voice = voice_id or self.default_voice or os.getenv("ELEVENLABS_DEFAULT_VOICE")
        if not voice or not re.fullmatch(r"[A-Za-z0-9]{10,40}", str(voice)):
            raise RuntimeError("No valid ElevenLabs voice chosen for this order")
        usual = {"stability": 0.5, "similarity_boost": 0.75, "speed": min(1.2, max(0.7, rate))}
        settings = {**usual, **self.voice_settings}
        pcm = b""
        for piece in self._split(text, self.CHAR_LIMITS.get(self.model, 5000) - 200):
            body = {"text": piece, "model_id": self.model, "voice_settings": settings}
            if "multilingual_v2" not in self.model:             # that model does not accept language_code
                body["language_code"] = self.language
            resp = httpx.post(f"{self.API}/v1/text-to-speech/{voice}", params={"output_format": "pcm_24000"},
                              headers={"xi-api-key": key, "Content-Type": "application/json"}, json=body, timeout=90.0)
            if resp.status_code != 200:
                raise RuntimeError(self._explain(resp))
            pcm += resp.content
        if not pcm:
            raise RuntimeError("ElevenLabs returned no audio")
        with wave.open(out_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sample_rate)
            w.writeframes(pcm)
        return int(len(pcm) / 2 / self.sample_rate * 1000)


class XTTSCloneTTS(TTSProvider):
    """Voice cloning via Coqui XTTS-v2 - clones the ACTUAL source speaker
    instead of using a fixed pretrained voice like Piper/Azure.

    !! CONSENT, EVERY TIME !! Only run this on audio where you have the
    speaker's consent to clone their voice. This is not a style note - a
    voice clone made without consent is a right-of-publicity problem at
    minimum and the exact mechanism behind voice-fraud deepfakes at worst.
    Confirm consent before every job that reaches this provider, not just
    once at prototype stage.

    Licensing: XTTS-v2 ships under Coqui's CPML (Coqui Public Model
    License), which carries commercial-use conditions. Read those terms
    yourself before this handles a real paying client's job.

    Much heavier than Piper: ~1.87GB model (one-time download), and with no
    GPU on this machine expect roughly 5-15x realtime synthesis - a 30s
    segment can take several minutes. Fine to queue overnight, not for
    same-session iteration.

    voice_id here means "path to a reference clip", NOT a named preset voice
    - it wants 6-20s of clean, single-speaker reference audio. pipeline.py
    auto-extracts one from the source audio (longest segment) when --voice
    isn't given explicitly.
    """
    name = "xtts"
    sample_rate = 24000
    MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"

    def __init__(self, reference_audio: str | None = None, language: str = "en"):
        self.reference_audio = reference_audio or os.getenv("KAULI_XTTS_REFERENCE")
        self.language = language
        self._tts = None

    def _load(self):
        if self._tts is None:
            from TTS.api import TTS
            self._tts = TTS(self.MODEL_NAME, progress_bar=False, gpu=False)
        return self._tts

    def synthesize(self, text: str, out_path: str, voice_id=None, rate: float = 1.0) -> int:
        ref = voice_id or self.reference_audio
        if not ref:
            raise RuntimeError(
                "XTTS needs a reference clip of the consenting speaker to "
                "clone. Pass voice_id=<path to a 6-20s clean reference wav>, "
                "or run this through pipeline.py, which auto-extracts one "
                "from the source audio.")
        tts = self._load()
        tts.tts_to_file(
            text=text, speaker_wav=ref, language=self.language,
            file_path=out_path, speed=max(rate, 0.5),
        )
        with wave.open(out_path, "rb") as w:
            return int(w.getnframes() / w.getframerate() * 1000)


class MMSTTS(TTSProvider):
    """Meta's MMS (Massively Multilingual Speech) TTS - real, free, local
    Swahili synthesis, via transformers' VitsModel. This is the actual
    gap Piper can't cover on its own for en->sw (Piper's real Swahili
    voice, sw_CD-lanfrica, exists but its underlying dataset's license
    couldn't be confirmed commercial-safe - see the module docstring).

    !! EVALUATION ONLY, NOT WIRED INTO REAL ORDERS !! MMS-TTS checkpoints
    (including facebook/mms-tts-swa) ship under CC-BY-NC 4.0 - explicitly
    NON-COMMERCIAL. That's real and confirmed (Hugging Face's own model
    card language), not a formality - using this for a real paying
    client's dub would violate the license. This class exists so it can
    be tried and heard, same as any other real evaluation; get_tts() and
    every order-creation path deliberately do NOT route to "mms" - that
    stays a manual, explicit choice (see kauli/cli.py --tts mms) until/
    unless a real commercially-licensed Swahili voice is set up (Azure's
    sw-KE-ZuriNeural/RafikiNeural, already built as AzureTTS above, is
    the actual safe-to-ship option - just needs AZURE_SPEECH_KEY).

    ~145MB model, one-time download on first use, no GPU required
    (VITS is fast enough on CPU for real dub-length segments)."""
    name = "mms"
    sample_rate = 16000
    # facebook/mms-tts-swa (Meta's base checkpoint) is real but requires a
    # Hugging Face account + access token to even view the model page
    # (confirmed live: a plain fetch returns 401) - Benjamin-png's public
    # fine-tune is a real, non-gated alternative, specifically tuned to
    # improve Swahili pronunciation over the base model. Same CC-BY-NC
    # lineage either way (a fine-tune of a non-commercial checkpoint
    # inherits that restriction) - still evaluation-only, see the class
    # docstring above.
    MODEL_NAME = "Benjamin-png/swahili-mms-tts-finetuned"

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or self.MODEL_NAME
        self._model = None
        self._tokenizer = None

    def _load(self):
        if self._model is None:
            from transformers import VitsModel, AutoTokenizer
            self._model = VitsModel.from_pretrained(self.model_name)
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
            self.sample_rate = self._model.config.sampling_rate
        return self._model, self._tokenizer

    def synthesize(self, text: str, out_path: str, voice_id=None, rate: float = 1.0) -> int:
        import torch
        model, tokenizer = self._load()
        inputs = tokenizer(text, return_tensors="pt")
        with torch.no_grad():
            output = model(**inputs).waveform
        # rate here means "speaking speed multiplier", same convention as
        # every other provider - VITS has no direct rate control, so this
        # resamples-by-stretch the generated waveform instead (a real,
        # if slightly less natural-sounding, approximation).
        samples = output.squeeze().numpy()
        if rate != 1.0:
            import numpy as np
            new_len = max(1, int(len(samples) / max(rate, 0.1)))
            samples = np.interp(
                np.linspace(0, len(samples) - 1, new_len), np.arange(len(samples)), samples)
        pcm = (samples * 32767).clip(-32768, 32767).astype("int16")
        with wave.open(out_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sample_rate)
            w.writeframes(pcm.tobytes())
        return int(len(pcm) / self.sample_rate * 1000)


_REGISTRY = {
    "stub": StubTTS, "piper": PiperTTS, "azure": AzureTTS, "xtts": XTTSCloneTTS, "mms": MMSTTS,
    "elevenlabs": ElevenLabsTTS,
}

# A small, realistic picker for jobs where actual voice cloning (see
# XTTSCloneTTS) is either not wanted or too slow to wait for - a
# reasonable gender/accent match beats the one fixed default voice every
# job used to get regardless of who's actually speaking. Keys are what
# gets stored on the order (orders.dub_voice = "piper:<key>"); paths are
# relative to the project root, matching how KAULI_PIPER_VOICE already
# points at data/voices/. Download with data/voices/ as the working
# directory:
#   curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/<en_XX>/<name>/medium/<file>.onnx
#   curl -LO https://huggingface.co/rhasspy/piper-voices/resolve/main/en/<en_XX>/<name>/medium/<file>.onnx.json
PIPER_VOICES = {
    "alba":   {"label": "Alba - British English (female)", "path": "data/voices/en_GB-alba-medium.onnx"},
    "alan":   {"label": "Alan - British English (male)", "path": "data/voices/en_GB-alan-medium.onnx"},
    "amy":    {"label": "Amy - US English (female)", "path": "data/voices/en_US-amy-medium.onnx"},
    "ryan":   {"label": "Ryan - US English (male)", "path": "data/voices/en_US-ryan-medium.onnx"},
    # Piper's "high" quality tier, not "medium" like the rest above -
    # noticeably more natural prosody from the same free/open model
    # family, no licensing cost or new provider. Used for the marketing
    # site's demo clip (webapp/static/demo-en.wav) and available here for
    # real dub orders too, not just marketing - same file either way.
    "lessac": {"label": "Lessac - US English (male, alternate, high quality)",
               "path": "data/voices/en_US-lessac-high.onnx"},
}


class ResilientTTS(TTSProvider):
    """Same 'use X first, fall back to Y automatically' pattern as
    kauli.providers.asr.TranskriptorASR and kauli.providers.mt.ResilientMT -
    here for TTS, with a real constraint neither of those has: there is
    only ever a safe fallback when the target language is English. Piper
    (the one local/free TTS option) has NO Swahili voice at all (see
    PIPER_VOICES above and this module's own header comment) - wrapping a
    Swahili-target Azure call in a Piper fallback would "succeed" by
    reading Swahili text in an English voice, which is worse than a clear
    failure. get_tts() only ever constructs this when target_lang == "en"."""
    def __init__(self, primary: TTSProvider, fallback: TTSProvider, fallback_name: str):
        self.primary = primary
        self.fallback = fallback
        self.fallback_name = fallback_name
        self.name = primary.name
        self.fallback_used = False
        self.fallback_reason: str | None = None

    @property
    def sample_rate(self) -> int:
        return self.fallback.sample_rate if self.fallback_used else self.primary.sample_rate

    def synthesize(self, text: str, out_path: str, voice_id=None, rate: float = 1.0) -> int:
        # Once fallen back, stay on the fallback for the rest of this job -
        # same reasoning as ResilientMT.translate: retrying a flaky primary
        # per segment risks a dub mixing two different providers' sample
        # rates/voices within one delivered file, which build_timeline
        # can't reconcile (see pipeline.run's own comment on this).
        if not self.fallback_used:
            try:
                return self.primary.synthesize(text, out_path, voice_id=voice_id, rate=rate)
            except Exception as exc:  # noqa: BLE001 - any primary failure means "fall back", not "fail the order"
                self.fallback_used = True
                self.fallback_reason = f"{self.primary.name} failed ({exc}) - used {self.fallback_name} instead"
        # voice_id is meaningless across providers (an Azure voice NAME
        # vs a Piper model PATH) - same reasoning kauli.pipeline's
        # resolve_voice_for_segment already guards on, applied here:
        # let the fallback provider use its own real default voice.
        return self.fallback.synthesize(text, out_path, voice_id=None, rate=rate)


# Voices, cheapest first: our own Piper voice (free) where it speaks the language, Azure next, ElevenLabs only for orders sold with a
# premium realistic voice. So an English dub that cannot use Piper moves to Azure, and Azure moves back to Piper for English.
TTS_FALLBACK_CHAIN = {"azure": "piper", "piper": "azure"}


def _tts_fallback_configured(name: str) -> bool:
    if name == "azure":
        return bool(os.environ.get("AZURE_SPEECH_KEY"))
    if name == "piper":
        return bool(PIPER_VOICES) and any(Path(v["path"]).exists() for v in PIPER_VOICES.values())
    return True


def get_tts(name: str, target_lang: str | None = None, **kwargs) -> TTSProvider:
    if name not in _REGISTRY:
        raise ValueError(f"Unknown TTS provider '{name}'. Options: {list(_REGISTRY)}")
    fallback_name = TTS_FALLBACK_CHAIN.get(name)
    if name == "elevenlabs":
        kwargs.setdefault("language", target_lang or "en")
        # A paid premium voice that fails must still produce a dub: English falls back to Piper and
        # Swahili to Azure (each speaks that language). The fallback is recorded in the job's
        # warnings so staff can see the premium voice was not delivered.
        fallback_name = "azure" if target_lang == "sw" and os.environ.get("AZURE_SPEECH_KEY") else (
            "piper" if target_lang == "en" else None)
    if name == "azure":
        kwargs.setdefault("language", target_lang if target_lang in AzureTTS.LANGUAGES else "sw")
    primary = _REGISTRY[name](**kwargs)
    # Piper's fallback needs target_lang == "en" - a hard requirement, not a preference - see
    # ResilientTTS's own docstring on why any other target makes it actively wrong. Azure speaks Swahili.
    if fallback_name and (target_lang in ("en", "sw") if fallback_name == "azure" else target_lang == "en") and _tts_fallback_configured(fallback_name):
        spare = _REGISTRY[fallback_name](language=target_lang) if fallback_name == "azure" and target_lang in AzureTTS.LANGUAGES else _REGISTRY[fallback_name]()
        return ResilientTTS(primary, spare, fallback_name)
    return primary
