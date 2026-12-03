"""Translation providers.

The important idea: translation is NOT a single call. We ask for several
candidates at different lengths, then pick the one that fits the timing budget
without losing meaning. See kauli/timing.py:choose_candidate.
"""
from __future__ import annotations

import json
import os
import re

# Names shown to Claude in the prompt, and used to decide which
# source-language-specific rules below actually apply. Kept next to
# app.py's SOURCE_LANGUAGES rather than importing it - webapp shouldn't be
# a required dependency of this package.
SOURCE_LANG_NAMES = {"sw": "Kenyan Kiswahili", "ki": "Kikuyu (Gikuyu)", "en": "English"}


# What the translator is told the target language is called. A code that is not here is passed as it is.
TARGET_LANG_NAMES = {
    "en": "English", "sw": "Kiswahili", "ki": "Kikuyu (Gikuyu)", "de": "German", "es": "Spanish", "fr": "French", "pt": "Portuguese",
    "it": "Italian", "nl": "Dutch", "zh": "Chinese (Mandarin)", "ar": "Arabic", "hi": "Hindi", "ja": "Japanese", "ko": "Korean", "ru": "Russian",
    "tr": "Turkish", "pl": "Polish", "uk": "Ukrainian", "id": "Indonesian", "vi": "Vietnamese", "th": "Thai", "he": "Hebrew", "fa": "Persian",
    "bn": "Bengali", "ur": "Urdu", "am": "Amharic", "af": "Afrikaans", "so": "Somali", "zu": "Zulu", "yo": "Yoruba", "ha": "Hausa",
}


def _target_name(code: str) -> str:
    return TARGET_LANG_NAMES.get(code, code)


def _build_system_prompt(source_lang: str, target_lang: str = "en") -> str:
    lang_name = SOURCE_LANG_NAMES.get(source_lang, source_lang)
    target_name = _target_name(target_lang)
    # The Swahili-clock offset ("saa kumi na moja jioni" = 17:00) is a
    # Swahili-specific convention - applying it to a different source
    # language would actively introduce a wrong-time bug, not just a
    # missed nuance, so it's gated on source_lang instead of being a
    # blanket rule.
    clock_rule = ""
    if source_lang == "sw":
        clock_rule = (
            '\n- SWAHILI CLOCK: Swahili hours run 6 hours offset from the international clock. '
            '"saa moja asubuhi"=07:00, "saa nne"=10:00, "saa kumi na moja jioni"=17:00. '
            'Convert every "saa ..." expression. Getting this wrong is the single worst error you can make.'
        )
    # Kikuyu (and any other language added to MANUAL_TRANSCRIPTION_LANGUAGES
    # in app.py) is much lower-resource for you than Kiswahili - real
    # translation quality here is unverified. Say so explicitly rather than
    # let a fluent-sounding guess hide a wrong translation from review.
    low_resource_note = ""
    if source_lang not in ("sw", "en"):
        low_resource_note = (
            f"\n- {lang_name} is a lower-resource language for you than Kiswahili - if a phrase's meaning "
            "is genuinely uncertain, reflect that with a LOWER confidence score and the \"unclear\" flag "
            "instead of producing a fluent-sounding guess. A human reviews anything you flag as uncertain; "
            "a confident-looking wrong translation is what actually reaches the client unreviewed."
        )
    return f"""You translate {lang_name} speech into natural spoken {target_name} for dubbing.

Rules:
- The target language is {target_name}, always, whatever language the source text is in. Never reply in another language, never ask a question, and never add commentary or notes outside the JSON object.
- Kenyan context. Expect English borrowings (order, store, deposit) and Sheng or code-switching with Kiswahili where natural. These are normal speech, not errors.{clock_rule}{low_resource_note}
- Preserve meaning and register. Never invent facts to fill time. Never drop facts to save time.
- Keep names, places and brands as-is.
- Output will be SPOKEN by a voice actor, so it must sound like speech, not prose.

Return ONLY a JSON object, no markdown fences, no preamble:
{{"literal": "...", "spoken": "...", "shorter": "...", "longer": "...", "notes": "...", "confidence": 0.0-1.0, "flags": ["sheng","time_expression","numbers","unclear"]}}

"literal" = faithful and complete.
"spoken"  = natural, aimed at the target character count given.
"shorter" = ~25% tighter than spoken, same meaning.
"longer"  = ~20% fuller than spoken, same meaning.
"notes"   = only when a non-obvious choice was made (idiom, clock conversion, cultural reference).
"""


# Kept for backward compatibility with anything importing the old constant
# directly (e.g. existing tests) - always the Kiswahili prompt, same text
# as before this change.
SYSTEM_PROMPT = _build_system_prompt("sw")


def parse_model_json(raw: str) -> dict | None:
    """The translation object inside a model's reply, however it is wrapped: after a preamble, inside a code fence, or followed by a note.
    None when the reply holds no object with a "spoken" or "literal"."""
    text = re.sub(r"^```(?:json)?|```$", "", raw or "", flags=re.MULTILINE).strip()
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = decoder.raw_decode(text[m.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and ("spoken" in obj or "literal" in obj):
            base = str(obj.get("spoken") or obj.get("literal") or "")
            for key in ("literal", "spoken", "shorter", "longer"):
                obj[key] = str(obj.get(key) or base) if key in ("literal", "spoken") else (obj.get(key) or None)
            obj.setdefault("notes", None)
            obj["confidence"] = float(obj.get("confidence") or 0.5)
            obj["flags"] = list(obj.get("flags") or [])
            return obj
    return None


_NOTE_PARA = re.compile(r"\n*\*\*Note:?\*\*.*?(?=\n\s*\n|\Z)", re.DOTALL)
_IF_YOU_NEED = re.compile(r"\n*If you need [^\n]*?\(\d+ characters[^)]*\)\.?", re.DOTALL)


def clean_model_leak(text: str | None) -> str:
    """Take a model's own commentary out of text that was stored as a translation: an embedded {"literal": ..., "spoken": ...} object is replaced
    by its spoken line, and "**Note:** ..." paragraphs (and the "If you need ..." follow-up) are removed. Text without any of that is returned
    unchanged, so it is safe to run over every translation."""
    if not text or ("{" not in text and "**Note" not in text):
        return text or ""
    out = text
    decoder = json.JSONDecoder()
    pos = 0
    while True:
        m = re.compile(r"\{\s*\"(?:literal|spoken)\"").search(out, pos)
        if not m:
            break
        try:
            obj, length = decoder.raw_decode(out[m.start():])
        except json.JSONDecodeError:
            pos = m.end()
            continue
        line = str(obj.get("spoken") or obj.get("literal") or "").strip() if isinstance(obj, dict) else ""
        out = out[:m.start()] + line + out[m.start() + length:]
        pos = m.start() + len(line)
    out = _IF_YOU_NEED.sub("", out)
    out = _NOTE_PARA.sub("", out)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{3,}", "\n\n", out)).strip()


class MTProvider:
    name = "base"

    def translate(self, text: str, target_chars: int, source_lang: str = "sw",
                  target_lang: str = "en") -> dict:
        raise NotImplementedError


class StubMT(MTProvider):
    name = "stub"

    FIXTURE = {
        "Habari yako, naitwa Wanjiru kutoka Duka Bora.": {
            "literal": "How are you, I am called Wanjiru from Duka Bora.",
            "spoken": "Hi, I'm Wanjiru calling from Duka Bora.",
            "shorter": "Hi, Wanjiru from Duka Bora.",
            "longer": "Hello there, my name is Wanjiru and I'm calling from Duka Bora.",
            "notes": "'Habari yako' is a greeting, not a question about health.",
            "confidence": 0.93, "flags": [],
        },
        "Nimepiga simu kuhusu ile order uliweka Jumatatu, imefika kwa store yetu ya Kilimani.": {
            "literal": "I have called about that order you placed on Monday, it has arrived at our store in Kilimani.",
            "spoken": "I'm calling about the order you placed Monday. It's arrived at our Kilimani branch.",
            "shorter": "Your Monday order has arrived at our Kilimani branch.",
            "longer": "I'm calling about that order you placed on Monday - it has now arrived at our store in Kilimani.",
            "notes": "'order' and 'store' are established borrowings, not ASR noise.",
            "confidence": 0.90, "flags": [],
        },
        "Kama uko sawa, unaweza kuja kuipick leo kabla ya saa kumi na moja jioni.": {
            "literal": "If you are okay, you can come and pick it today before the eleventh hour of the evening.",
            "spoken": "If that works, you can collect it today before five p.m.",
            "shorter": "You can collect it today before five.",
            "longer": "If that works for you, you're welcome to come and pick it up today, any time before five in the evening.",
            "notes": "SWAHILI CLOCK: 'saa kumi na moja jioni' = 17:00, not 11:00.",
            "confidence": 0.79, "flags": ["sheng", "time_expression"],
        },
    }

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        return self.FIXTURE.get(text, {
            "literal": text, "spoken": text, "shorter": text, "longer": text,
            "notes": None, "confidence": 0.5, "flags": ["unclear"],
        })


class ClaudeMT(MTProvider):
    """Quality option. Costs cents per hour of audio at Haiku prices, and it is
    far better than generic NMT at register, Sheng and length-targeted paraphrase.
    Set ANTHROPIC_API_KEY."""
    name = "claude"

    # Best current understanding of Haiku-tier pricing per the Anthropic API,
    # $ per token (not per million) so per-call math below stays simple -
    # verify against console.anthropic.com/settings/billing before trusting
    # this for real budgeting; pricing can change and this isn't fetched live.
    PRICE_PER_INPUT_TOKEN = 1.0 / 1_000_000
    PRICE_PER_OUTPUT_TOKEN = 5.0 / 1_000_000

    def __init__(self, model: str = "claude-haiku-4-5-20251001", max_tokens: int = 900):
        self.model = model
        self.max_tokens = max_tokens
        self._client = None
        self.total_cost_usd = 0.0  # accumulates across every translate() call on this instance
        self.total_calls = 0

    def _c(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        return self._client

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        lang_name = _target_name(target_lang)
        user = (
            f"Source ({source_lang}): {text}\n"
            f"Target language: {lang_name}\n"
            f"Target length for 'spoken': about {target_chars} characters "
            f"(this is a hard timing budget for dubbing)."
        )
        raw = ""
        for attempt in range(2):
            resp = self._c().messages.create(
                model=self.model, max_tokens=self.max_tokens,
                system=_build_system_prompt(source_lang, target_lang),
                messages=[{"role": "user", "content": user + ("" if attempt == 0 else "\n\nReturn ONLY the JSON object described, with nothing before or after it.")}],
            )
            # Real usage from the response, not an estimate - this is what
            # feeds the ops dashboard's daily-spend figure (see worker.py /
            # staff_ops.html), which is the actual protection against a
            # bugged retry loop or malicious automation quietly running up a
            # bill unnoticed.
            if resp.usage:
                self.total_cost_usd += (resp.usage.input_tokens * self.PRICE_PER_INPUT_TOKEN +
                                         resp.usage.output_tokens * self.PRICE_PER_OUTPUT_TOKEN)
            self.total_calls += 1
            raw = "".join(b.text for b in resp.content if b.type == "text").strip()
            parsed = parse_model_json(raw)
            if parsed is not None:
                return parsed
        # A reply that is not a translation is never stored as one: the caller falls back to another provider, or the order is retried,
        # instead of the model's own commentary reaching the customer as their translated text.
        raise ValueError("Claude replied with something that is not a translation: " + raw[:120].replace("\n", " "))


class AwsTranslateMT(MTProvider):
    """$15/million chars, 2M chars/month free for 12 months on new accounts.
    Cheap and fine for the literal variant, but it cannot paraphrase to length -
    so it gives you one candidate, not four. Use it as a cost fallback."""
    name = "aws-translate"

    def __init__(self, region: str = "eu-west-1"):
        self.region = region
        self._client = None

    def _c(self):
        if self._client is None:
            import boto3
            self._client = boto3.client("translate", region_name=self.region)
        return self._client

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        r = self._c().translate_text(Text=text, SourceLanguageCode=source_lang,
                                     TargetLanguageCode=target_lang)
        t = r["TranslatedText"]
        return {"literal": t, "spoken": t, "shorter": None, "longer": None,
                "notes": None, "confidence": 0.7, "flags": []}


class LaraMT(MTProvider):
    """Free-tier option: Lara Translate, by Translated (the company behind
    MyMemory and 25+ years of professional MT). Real adaptive NMT across
    200+ language pairs including Swahili - meaningfully better than
    LocalMT below, though not as good as ClaudeMT at Sheng/register/
    length-targeted paraphrase. 10,000 characters/month free, no credit
    card - see developers.laratranslate.com to sign up and
    support.laratranslate.com/en/api-key-for-laras-api to generate a key
    pair (Dashboard -> API credentials -> Create new credentials -> Download
    Credentials immediately, it's only shown once).

    Set LARA_ACCESS_KEY_ID and LARA_ACCESS_KEY_SECRET. Requires the
    lara-sdk package (pip install lara-sdk).

    Like AwsTranslateMT, this returns ONE translation, not four
    length-targeted candidates - duration fitting only ever has
    'literal'/'spoken' (identical here) to work with. The 10k/month quota
    is small: budget roughly a handful of dub orders a month before
    hitting it, not real production volume - a genuine stopgap until a
    paid provider makes sense, not a long-term default."""
    name = "lara"

    # Lara wants full BCP-47-ish codes, not the bare "sw"/"en" this app
    # uses everywhere else - mapped here only, never renamed system-wide.
    # Kikuyu deliberately has no entry - app.py's create_order already
    # refuses a Kikuyu order any MT provider but Claude (see
    # MANUAL_TRANSCRIPTION_LANGUAGES), so this never needs to guess at one.
    # Our short codes -> Lara's locale codes (checked against
    # developers.laratranslate.com/docs/supported-languages, 2026-10-28). All
    # 77 of our transcription languages are covered, plus Kikuyu (ki-KE), which
    # Lara supports - quality on Kikuyu is unverified, so it is only ever used
    # on the human-reviewed tier. Spanish uses Latin-American Spanish (es-419)
    # for a US audience; Cantonese text maps to Hong Kong Chinese (zh-HK).
    LANG_CODES = {
        "sw": "sw-KE", "en": "en-US", "ki": "ki-KE",
        "af": "af-ZA", "am": "am-ET", "ar": "ar-SA", "az": "az-AZ", "bg": "bg-BG", "bn": "bn-BD",
        "bs": "bs-BA", "ca": "ca-ES", "cs": "cs-CZ", "cy": "cy-GB", "da": "da-DK", "de": "de-DE",
        "el": "el-GR", "es": "es-419", "et": "et-EE", "eu": "eu-ES", "fa": "fa-IR", "fi": "fi-FI",
        "tl": "fil-PH", "fr": "fr-FR", "ga": "ga-IE", "gl": "gl-ES", "gu": "gu-IN", "he": "he-IL",
        "hi": "hi-IN", "hr": "hr-HR", "hu": "hu-HU", "hy": "hy-AM", "id": "id-ID", "is": "is-IS",
        "it": "it-IT", "ja": "ja-JP", "jv": "jv-ID", "ka": "ka-GE", "kk": "kk-KZ", "km": "km-KH",
        "kn": "kn-IN", "ko": "ko-KR", "lo": "lo-LA", "lt": "lt-LT", "lv": "lv-LV", "mk": "mk-MK",
        "ml": "ml-IN", "mn": "khk-MN", "mr": "mr-IN", "ms": "ms-MY", "mt": "mt-MT", "my": "my-MM",
        "ne": "ne-NP", "nl": "nl-NL", "no": "nb-NO", "pa": "pa-IN", "pl": "pl-PL", "ps": "ps-PK",
        "pt": "pt-BR", "ro": "ro-RO", "ru": "ru-RU", "si": "si-LK", "sk": "sk-SK", "sl": "sl-SI",
        "so": "so-SO", "sq": "sq-AL", "sr": "sr-Cyrl-RS", "sv": "sv-SE", "ta": "ta-IN", "te": "te-IN",
        "th": "th-TH", "tr": "tr-TR", "uk": "uk-UA", "ur": "ur-PK", "uz": "uzn-UZ", "vi": "vi-VN",
        "zh": "zh-CN", "yue": "zh-HK",
    }
    # Lara bills per SOURCE character (never on the translated output):
    # about $25 per 1,000,000 characters on the Pro plan (USD list price;
    # EUR 20 in some regions), $20 on Team. Planning figure for the margin
    # dashboard, not an invoice.
    PRICE_PER_CHAR_USD = 25.0 / 1_000_000

    def __init__(self):
        self._client = None
        self.total_cost_usd = 0.0
        self.total_chars_used = 0  # against the real 10,000/month free quota - track it,
        # don't just assume it's fine (see the class docstring on how little that actually covers)

    def _c(self):
        if self._client is None:
            from lara_sdk import Translator, Credentials
            creds = Credentials(
                access_key_id=os.environ["LARA_ACCESS_KEY_ID"],
                access_key_secret=os.environ["LARA_ACCESS_KEY_SECRET"],
            )
            self._client = Translator(creds)
        return self._client

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        src = self.LANG_CODES.get(source_lang, source_lang)
        tgt = self.LANG_CODES.get(target_lang, target_lang)
        res = self._c().translate(text, source=src, target=tgt)
        out = (res.translation or "").strip()
        self.total_chars_used += len(text)
        self.total_cost_usd += len(text) * self.PRICE_PER_CHAR_USD
        return {
            "literal": out, "spoken": out, "shorter": None, "longer": None,
            "notes": "Lara: one translation, no length-targeted paraphrase - "
                     "duration fitting only has this one candidate to work with.",
            "confidence": 0.75 if out else 0.0,
            "flags": [] if out else ["unclear"],
        }


class LocalMT(MTProvider):
    """PLACEHOLDER - free, local, offline via HuggingFace transformers
    (Helsinki-NLP/opus-mt-swc-en, MarianMT). No API key, no cost, no network
    after the first model download (~300MB, cached forever).

    Read this before trusting its output for a paying client:
      - The model is trained on 'swc' (Congo Swahili), not Kenyan Swahili.
        Standard Swahili should come through fine; Sheng and Kenyan-specific
        idiom/loanwords will be noticeably weaker than ClaudeMT.
      - It returns ONE translation, not four length-targeted candidates -
        there is no 'spoken'/'shorter'/'longer' paraphrase, so duration
        fitting only ever has 'literal' to work with.
      - It has NO awareness of the Swahili clock offset rule ("saa kumi na
        moja jioni" = 17:00) that ClaudeMT's system prompt explicitly
        handles. Confidence is therefore capped low enough that every
        segment trips the pipeline's low_mt_confidence review flag - do
        NOT relax that just because this provider "seems fine" on a sample.
    Swap to --mt claude once ANTHROPIC_API_KEY is set. This exists purely so
    the pipeline can run end-to-end on real audio for zero cost until then.
    """
    name = "local"
    MODEL_NAME = "Helsinki-NLP/opus-mt-swc-en"

    def __init__(self):
        self._tokenizer = None
        self._model = None

    def _load(self):
        if self._model is None:
            from transformers import MarianMTModel, MarianTokenizer
            self._tokenizer = MarianTokenizer.from_pretrained(self.MODEL_NAME)
            # low_cpu_mem_usage=False is deliberate, not a default left in
            # place: newer transformers versions build the model on a
            # "meta" device first (shape/dtype only, no real data) as a
            # memory-saving fast-init path, then materialize real weights
            # afterward. MarianMT's tied embeddings (shared.weight /
            # encoder.embed_tokens.weight / decoder.embed_tokens.weight /
            # lm_head.weight all alias each other) can come out of that
            # path with one alias still stuck on meta - real, this is
            # exactly the "Tensor.item() cannot be called on meta tensors"
            # error a real re-translate hit in production. This ~300MB
            # model has no real memory pressure to save by using the fast
            # path anyway - forcing the old, fully-materialized-on-CPU-
            # from-the-start load path is strictly safer here, not slower
            # in any way that matters.
            self._model = MarianMTModel.from_pretrained(self.MODEL_NAME, low_cpu_mem_usage=False)
        return self._tokenizer, self._model

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        tokenizer, model = self._load()
        batch = tokenizer([text], return_tensors="pt", padding=True, truncation=True)
        generated = model.generate(**batch, max_new_tokens=256)
        out = tokenizer.decode(generated[0], skip_special_tokens=True).strip()
        return {
            "literal": out, "spoken": out, "shorter": None, "longer": None,
            "notes": "LocalMT placeholder (opus-mt-swc-en): no Swahili-clock "
                     "handling, no length-targeted paraphrase - verify against source.",
            "confidence": 0.55,
            "flags": ["local_mt_placeholder"],
        }


class AzureTranslateMT(MTProvider):
    """Real, commercially-licensed, direction-aware MT via Azure AI
    Translator - built to replace LocalMT below on Free/Pro tier.

    Real bug this fixes, not just a quality upgrade: LocalMT is
    Helsinki-NLP/opus-mt-swc-en, a Swahili-TO-English-ONLY model - it
    ignores source_lang/target_lang entirely and always runs text
    through that one fixed direction. On an en->sw order (Free/Pro
    tier), that meant feeding ENGLISH text into a model trained to
    output English FROM Swahili - not just weaker, actually nonsensical
    regardless of input. Azure Translator is genuinely bidirectional
    (confirmed: Swahili `sw` is a real supported language, both
    directions, via Microsoft's own current language-support docs) and
    commercially licensed - 2,000,000 characters/month free, real
    pay-as-you-go pricing beyond that (nowhere close to what a real
    order's transcript volume would need to worry about).

    Like AwsTranslateMT/LaraMT, this returns ONE translation, not four
    length-targeted candidates - duration fitting only has 'literal'/
    'spoken' (identical here) to work with. Set AZURE_TRANSLATOR_KEY
    and AZURE_TRANSLATOR_REGION (a Translator resource, NOT the same
    resource as AZURE_SPEECH_KEY/AZURE_SPEECH_REGION - see
    kauli/providers/tts.py:AzureTTS for that one)."""
    name = "azure-translate"
    ENDPOINT = "https://api.cognitive.microsofttranslator.com/translate"

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        import httpx
        import uuid as _uuid
        resp = httpx.post(
            self.ENDPOINT,
            params={"api-version": "3.0", "from": source_lang, "to": target_lang},
            headers={
                "Ocp-Apim-Subscription-Key": os.environ["AZURE_TRANSLATOR_KEY"],
                "Ocp-Apim-Subscription-Region": os.environ["AZURE_TRANSLATOR_REGION"],
                "Content-Type": "application/json",
                "X-ClientTraceId": str(_uuid.uuid4()),
            },
            json=[{"text": text}],
            timeout=15,
        )
        resp.raise_for_status()
        out = resp.json()[0]["translations"][0]["text"]
        return {
            "literal": out, "spoken": out, "shorter": None, "longer": None,
            "notes": "Azure Translator: one translation, no length-targeted paraphrase - "
                     "duration fitting only has this one candidate to work with.",
            "confidence": 0.75 if out else 0.0,
            "flags": [] if out else ["unclear"],
        }


class MadladMT(MTProvider):
    """Kauli's own translation engine: Google's MADLAD-400 (3B, Apache-2.0, so fine to sell with), converted to CTranslate2 int8 and run
    on our own server. No API key, no per-character cost, no quota that can run out: this is what an order falls back to when a paid
    translation service fails or is not connected, and what staff can switch a failed order to.

    It covers every language Kauli sells (English, Swahili, Kikuyu, Spanish, French, German, Chinese) in both directions. It returns ONE
    translation, like the other plain engines, so duration fitting has only the literal text to work with. Slower than a paid service
    (a few seconds a sentence on 3 CPU threads) and about 3 GB of RAM while loaded, so the model is loaded once and kept.

    The converted model folder is made by scripts/prepare_madlad.py and lives on the persistent volume:
    webapp/data/models/madlad400-3b-mt-ct2 (or wherever KAULI_MADLAD_DIR points)."""
    name = "madlad"
    cost_per_char_usd = 0.0
    _lock = None
    _translator = None
    _sp = None

    @staticmethod
    def model_dir():
        from pathlib import Path
        return Path(os.environ.get("KAULI_MADLAD_DIR") or Path(__file__).resolve().parents[2] / "webapp" / "data" / "models" / "madlad400-3b-mt-ct2")

    @staticmethod
    def pair_ok(source_lang: str, target_lang: str) -> bool:
        """Where it can be trusted. Measured on real sentences: Swahili to English and the major languages in both directions are good
        enough for a last-resort fallback. English to Swahili is not (wrong grammar, wrong words, and it turned Monday into Sunday),
        and Kikuyu is wrong, so those pairs are refused rather than delivered badly."""
        return target_lang not in ("sw", "ki") and source_lang != "ki"

    @classmethod
    def available(cls) -> bool:
        """The converted model is on disk and the runtime can load it."""
        d = cls.model_dir()
        if not ((d / "model.bin").exists() and (d / "spiece.model").exists()):
            return False
        try:
            import ctranslate2  # noqa: F401
            import sentencepiece  # noqa: F401
        except ImportError:
            return False
        return True

    @classmethod
    def _load(cls):
        import threading
        if cls._lock is None:
            cls._lock = threading.Lock()
        with cls._lock:
            if cls._translator is None:
                import ctranslate2
                import sentencepiece as spm
                d = cls.model_dir()
                cls._sp = spm.SentencePieceProcessor(model_file=str(d / "spiece.model"))
                cls._translator = ctranslate2.Translator(str(d), device="cpu", compute_type="int8", inter_threads=1,
                                                         intra_threads=int(os.environ.get("KAULI_MADLAD_THREADS", "3")))
        return cls._translator, cls._sp

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        text = (text or "").strip()
        if not self.pair_ok(source_lang, target_lang):
            raise ValueError(f"our own translation model is not reliable for {source_lang} to {target_lang}")
        if not text:
            return {"literal": "", "spoken": "", "shorter": None, "longer": None, "notes": "", "confidence": 0.0, "flags": ["unclear"]}
        translator, sp = self._load()
        tokens = sp.encode(f"<2{target_lang}> {text}", out_type=str) + ["</s>"]
        with self._lock:                       # one sentence at a time: the model already uses every CPU thread it is given
            result = translator.translate_batch([tokens], beam_size=4, max_decoding_length=max(64, min(512, len(tokens) * 3)),
                                                no_repeat_ngram_size=4)
        out = sp.decode(result[0].hypotheses[0]).strip()
        return {
            "literal": out, "spoken": out, "shorter": None, "longer": None,
            "notes": "Kauli's own translation model (MADLAD-400): one translation, no length-targeted paraphrase."
                     + (" Swahili clock times (saa kumi na moja = 5 pm) and loan words need a human check." if source_lang == "sw" else ""),
            # Swahili is the weaker direction (clock times and mixed-in English words went wrong in testing): low enough to be flagged for review
            "confidence": (0.5 if source_lang == "sw" else 0.7) if out else 0.0,
            "flags": [] if out else ["unclear"],
        }


_REGISTRY = {
    "stub": StubMT, "claude": ClaudeMT, "aws-translate": AwsTranslateMT,
    "local": LocalMT, "lara": LaraMT, "azure-translate": AzureTranslateMT, "madlad": MadladMT,
}


class ResilientMT(MTProvider):
    """The chosen translator, with every other connected one behind it.

    When one fails, the next is tried on the same line, and so on down the list, so an order only fails when no
    translator at all can take it. The one that answers is kept for the rest of the job: going back to a flaky
    provider line by line would stitch two models' style and terms into one delivered order. fallback_used,
    fallback_name and fallback_reason say what happened (the same names the speech-to-text and voice wrappers use);
    fallback_notes has one line for each provider that failed."""

    def __init__(self, primary: MTProvider, backups: list[MTProvider]):
        self.primary = primary
        self.backups = backups
        self.name = primary.name
        self.fallback_name = backups[0].name
        self.fallback_used = False
        self.fallback_reason: str | None = None
        self.fallback_notes: list[str] = []
        self._at = 0                                         # position in [primary, *backups] of the translator in use

    @property
    def total_cost_usd(self) -> float:
        # Every provider's real cost: whatever one spent before failing is still spent.
        return sum(getattr(p, "total_cost_usd", 0.0) for p in (self.primary, *self.backups))

    def translate(self, text: str, target_chars: int, source_lang="sw", target_lang="en") -> dict:
        chain = [self.primary, *self.backups]
        failed: list[tuple[str, Exception]] = []
        for at in range(self._at, len(chain)):
            provider = chain[at]
            if at and not _takes_pair(provider.name, source_lang, target_lang):
                continue
            try:
                result = provider.translate(text, target_chars, source_lang, target_lang)
            except Exception as exc:  # noqa: BLE001 - any failure means "try the next one", not "fail the order"
                failed.append((provider.name, exc))
                continue
            if at != self._at:
                self._moved_to(at, provider.name, failed)
            return result
        if len(failed) == 1:
            raise failed[0][1]
        tried = "; ".join(f"{n}: {e}" for n, e in failed)
        raise RuntimeError(f"No translator could take this line. {tried}") from failed[0][1]

    def _moved_to(self, at: int, name: str, failed: list) -> None:
        self._at = at
        self.fallback_used = True
        self.fallback_name = name
        self.fallback_notes += [f"{n} failed ({exc}) - used {name} instead" for n, exc in failed]
        self.fallback_reason = self.fallback_notes[0]


# What to try when the chosen translator fails, in order; only the ones really connected are used. Azure comes early
# because it takes the most language pairs. Kauli's own model comes last: slower, and refused for some pairs, but it
# can never run out of quota.
MT_FALLBACK_CHAIN = {"claude": ["azure-translate", "lara", "madlad"],
                     "aws-translate": ["azure-translate", "lara", "madlad"],
                     "lara": ["azure-translate", "madlad"], "azure-translate": ["lara", "madlad"],
                     "madlad": ["azure-translate", "lara"]}


def _takes_pair(name: str, source_lang: str, target_lang: str) -> bool:
    """Kikuyu only ever goes to the two translators chosen for it, also as a backup."""
    return name in ("claude", "lara") if "ki" in (source_lang, target_lang) else True


def _every_provider(name: str) -> bool:
    return True


# The web app points this at its provider switchboard, so a translator staff turned off is not used as a backup either.
fallback_allowed = _every_provider


def _mt_fallback_configured(name: str) -> bool:
    """Whether the fallback candidate actually has what it needs to run -
    never wrap a primary in a fallback that would just fail too (silently
    swapping one exception for a different, equally-broken one)."""
    if name == "azure-translate":
        return bool(os.environ.get("AZURE_TRANSLATOR_KEY"))
    if name == "claude":
        return bool(os.environ.get("ANTHROPIC_API_KEY"))
    if name == "aws-translate":
        return bool(os.environ.get("AWS_ACCESS_KEY_ID"))
    if name == "lara":
        return bool(os.environ.get("LARA_ACCESS_KEY_ID"))
    if name == "madlad":
        return MadladMT.available()
    return True


def get_mt(name: str, **kwargs) -> MTProvider:
    if name not in _REGISTRY:
        raise ValueError(f"Unknown MT provider '{name}'. Options: {list(_REGISTRY)}")
    primary = _REGISTRY[name](**kwargs)
    chain = MT_FALLBACK_CHAIN.get(name, [])
    backups = [_REGISTRY[f]() for f in chain if _mt_fallback_configured(f) and fallback_allowed(f)]
    return ResilientMT(primary, backups) if backups else primary
