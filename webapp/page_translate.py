"""Every page in the visitor's own language, not just the screens we translated by hand.

A visitor who reads Chinese should see Chinese everywhere: the public pages, sign-in, the order screens, billing, checkout, the account,
the messages after an action, and the emails. The hand-written catalog (webapp/ui_text.py) covers the main screens with careful wording;
this module covers everything else by translating the page's own words as the page is sent, so no screen can be left in English by accident.

How it works, in short:
  * the finished HTML is scanned for the words a person reads (text, button and field labels, image descriptions, page titles and search
    descriptions, structured data), leaving code, styles, transcripts (anything marked lang= or translate="no") and names alone;
  * each distinct sentence is translated once with Azure Translator and remembered for good in the database (table ui_translations), so a
    page that has been seen once in a language is instant afterwards and costs nothing more;
  * brand and product names (Kauli, Paystack, M-Pesa, YouTube, file formats...) are fenced off so they are never translated;
  * strings that are already in the target language (the hand-written catalog) are recognised and left as they are;
  * if the translator is slow or down, the visitor gets the page with whatever was translated and the rest in English, and the page is
    marked noindex so a half-translated page is never listed by a search engine.
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import db

# our language code -> Azure Translator code
AZURE_CODES = {"es": "es", "zh": "zh-Hans", "ar": "ar", "fr": "fr", "pt": "pt", "de": "de", "hi": "hi", "ja": "ja", "ko": "ko", "sw": "sw"}

# names that must come out exactly as they go in
BRAND_TERMS = ("Forge Media Services", "Microsoft Teams", "Airtel Money", "Kauli", "Paystack", "M-Pesa", "YouTube", "Google", "Spotify", "Slack", "Notion",
               "Zoom", "ElevenLabs", "WhatsApp", "Transkriptor", "Word", "PDF", "TXT", "SRT", "VTT", "CSV", "API", "MCP", "Ereri")
_BRAND_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in sorted(BRAND_TERMS, key=len, reverse=True)) + r")\b")

_SCRIPT_RANGES = {
    "zh": r"一-鿿㐀-䶿", "ja": r"぀-ヿ一-鿿", "ko": r"가-힯ᄀ-ᇿ", "ar": r"؀-ۿݐ-ݿ",
    "hi": r"ऀ-ॿ",
}
_SCRIPT_RE = {k: re.compile(f"[{v}]") for k, v in _SCRIPT_RANGES.items()}

_EN_STOP = frozenset("the a an and or of to in on for with your you we our is are be this that it as at by from not can will have has more all".split())
_OTHER_STOP = {
    "es": frozenset("el la los las de del y o en con para por que es un una su sus tu tus se al como mas pero".split()),
    "fr": frozenset("le la les des de du et ou en avec pour par que est un une son ses votre vos au aux comme plus mais".split()),
    "pt": frozenset("o a os as de do da dos das e ou em com para por que e um uma seu sua seus suas ao como mais mas".split()),
    "de": frozenset("der die das den dem des und oder in mit fur von zu ist ein eine sein ihre ihr nicht auch als wie mehr aber".split()),
    "sw": frozenset("na ya wa kwa ni la za katika kama hii huu yako yetu au pia lakini kwenye hadi".split()),
}


def _h(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()


# ------------------------------------------------------------------------------------------------------- what is worth translating
def needs_translation(text: str, lang: str) -> bool:
    s = text.strip()
    if len(s) < 2 or len(s) > 9000:
        return False
    if not re.search(r"[A-Za-z]", s):
        return False                                                    # numbers, symbols, or already in another script
    if lang in _SCRIPT_RE and _SCRIPT_RE[lang].search(s):
        return False                                                    # already in the target language
    if re.match(r"^(https?://|www\.|mailto:|tel:|[\w.+-]+@[\w-]+\.)", s) or re.match(r"^[#.]?[\w-]+(?:[_/.:#@][\w-]+)+$", s):
        return False                                                    # a link, an address, an identifier
    if re.fullmatch(r"[\W\d_]*(?:\$|US\$|USD|KES|KSh)?[\d.,\s]*(?:min|mins|MB|GB|%|s|h)?[\W]*", s):
        return False
    stop_other = _OTHER_STOP.get(lang)
    if stop_other:
        words = re.findall(r"[a-zA-ZÀ-ÿ']+", s.lower())
        en = sum(1 for w in words if w in _EN_STOP)
        other = sum(1 for w in words if w in stop_other)
        if other > en or (other and not en and len(words) > 2):
            return False                                                # already written in the target language
        if re.search(r"[À-ÿ]", s) and not en:
            return False                                                # accented words and no English: already translated
    return True


def _fence(text: str) -> str:
    """The text as HTML for the translator, with brand names marked do-not-translate."""
    escaped = _html.escape(text, quote=False)
    escaped = re.sub(r"\{[A-Za-z_]+\}", lambda m: f'<span class="notranslate">{m.group(0)}</span>', escaped)       # a gap a script fills in, like {n}
    return _BRAND_RE.sub(lambda m: f'<span class="notranslate">{m.group(1)}</span>', escaped)


def _unfence(text: str) -> str:
    return _html.unescape(re.sub(r"</?span[^>]*>", "", text or ""))


# --------------------------------------------------------------------------------------------------------------------- the cache
_mem: dict[tuple[str, str], str] = {}
_lock = threading.Lock()


def _cache_get(lang: str, texts: list[str]) -> dict[str, str]:
    hits: dict[str, str] = {}
    missing = []
    with _lock:
        for t in texts:
            v = _mem.get((lang, _h(t)))
            if v is not None:
                hits[t] = v
            else:
                missing.append(t)
    if missing:
        conn = db.get_conn()
        try:
            for i in range(0, len(missing), 400):
                part = missing[i:i + 400]
                hashes = {_h(t): t for t in part}
                marks = ",".join("?" for _ in hashes)
                rows = conn.execute(f"SELECT h, text FROM ui_translations WHERE lang = ? AND h IN ({marks})", (lang, *hashes)).fetchall()
                with _lock:
                    for r in rows:
                        t = hashes[r["h"]]
                        hits[t] = r["text"]
                        _mem[(lang, r["h"])] = r["text"]
        except Exception:  # noqa: BLE001 - a missing table on an old database just means nothing is cached yet
            pass
        finally:
            conn.close()
    return hits


def _cache_put(lang: str, pairs: dict[str, str]) -> None:
    if not pairs:
        return
    with _lock:
        for t, v in pairs.items():
            _mem[(lang, _h(t))] = v
    conn = db.get_conn()
    try:
        conn.executemany("INSERT OR REPLACE INTO ui_translations (h, lang, text, created_at) VALUES (?, ?, ?, ?)",
                         [(_h(t), lang, v, time.time()) for t, v in pairs.items()])
        conn.commit()
    except Exception:  # noqa: BLE001
        pass
    finally:
        conn.close()


# ---------------------------------------------------------------------------------------------------------------------- Azure
def _azure_ready() -> bool:
    return bool(os.environ.get("AZURE_TRANSLATOR_KEY") and os.environ.get("AZURE_TRANSLATOR_REGION"))


def configured() -> bool:
    """A translator is set up: Azure, or Claude standing in for it."""
    return _azure_ready() or bool(os.environ.get("ANTHROPIC_API_KEY"))


_failure: dict = {"at": 0.0, "detail": "", "auth": False}
AUTH_PAUSE_SECONDS = 600        # after the key is refused, wait this long before asking again (every page would ask)


def health() -> tuple[bool, str]:
    """(working, what went wrong last) for the Diagnostics page. A refused key stays red until a call works again."""
    if not configured():
        return False, "no key set"
    stand_in = _claude_available()
    if _claude_failure["at"] and (not _azure_ready() or _failure["at"]):
        when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(_claude_failure["at"]))
        azure = f"Azure: {_failure['detail']}; " if _failure["at"] else ""
        claude = f"Claude: {_claude_failure['detail']} (last seen {when})"
        return False, f"{azure}{claude}; new words stay in English until it works"
    if _failure["at"] and (_failure["auth"] or time.time() - _failure["at"] < 3600):
        when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(_failure["at"]))
        if stand_in:
            return True, f"Azure: {_failure['detail']} (last seen {when}); Claude is translating instead"
        return False, f"{_failure['detail']} (last seen {when}); new words stay in English until it works"
    return True, ""


def _note_failure(detail: str, auth: bool) -> None:
    if not _failure["at"] or time.time() - _failure["at"] > 600:
        line = {"level": "error", "service": "page_translate", "message": f"translator failed: {detail}"}
        print(json.dumps(line), flush=True)
    _failure.update(at=time.time(), detail=detail, auth=auth)


def _paused() -> bool:
    return _failure["auth"] and time.time() - _failure["at"] < AUTH_PAUSE_SECONDS


def _azure_batch(texts: list[str], lang: str, timeout: float) -> list[str] | None:
    import httpx
    if _paused() or not _azure_ready():
        return None
    try:
        resp = httpx.post(
            "https://api.cognitive.microsofttranslator.com/translate",
            params={"api-version": "3.0", "from": "en", "to": AZURE_CODES[lang], "textType": "html"},
            headers={"Ocp-Apim-Subscription-Key": os.environ["AZURE_TRANSLATOR_KEY"], "Ocp-Apim-Subscription-Region": os.environ["AZURE_TRANSLATOR_REGION"],
                     "Content-Type": "application/json"},
            json=[{"text": _fence(t)} for t in texts], timeout=timeout)
        if resp.status_code in (401, 403):
            _note_failure(f"the translator refused the key (HTTP {resp.status_code})", auth=True)
            return None
        resp.raise_for_status()
        out = [_unfence(item["translations"][0]["text"]) for item in resp.json()]
        _failure.update(at=0.0, detail="", auth=False)
        return out
    except Exception as exc:  # noqa: BLE001 - the page is served either way
        _note_failure(f"the translator call failed ({type(exc).__name__})", auth=False)
        return None


# ------------------------------------------------------------------------------------------------------------- Claude
# When Azure is down or refuses its key, Claude translates instead, in the background: the page is served at once
# with what is already known (and marked noindex), and the missing sentences are ready for the next visitor.
CLAUDE_MODEL = "claude-haiku-5-5"                    # TRANSLATE_CLAUDE_MODEL overrides it
LANG_NAMES = {"es": "Spanish (neutral Latin American)", "zh": "Simplified Chinese", "ar": "Modern Standard Arabic",
              "fr": "French", "pt": "Brazilian Portuguese", "de": "German", "hi": "Hindi", "ja": "Japanese",
              "ko": "Korean", "sw": "Swahili (Kenyan usage)"}
CLAUDE_SYSTEM = """You translate the website and app of Kauli, a premium service for transcription, translation,
subtitles and dubbing.
You get a JSON array of English strings: page text, buttons, labels, headings, search descriptions.
Rules:
- Translate each string into {lang}, in the natural, polished register of a premium software product.
  Use the polite form where the language has one (usted, vous, Sie, desu/masu).
- Keep every HTML tag and entity exactly as it is.
- Text inside <span class="notranslate">...</span> must come out unchanged.
- Keep numbers, prices, currency codes, file formats, email addresses and links unchanged.
- Do not add, drop or explain anything. A short label stays a short label.
- "independent contractors" are the people who check the work: never translate it as "freelancers".
Answer with only a JSON array of the translated strings, the same length and order as the input."""
_claude_failure: dict = {"at": 0.0, "detail": "", "auth": False}
_queue: dict[str, set[str]] = {}
_worker: dict = {"thread": None}
_KEEP = re.compile(r'<span class="notranslate">.*?</span>')


def _claude_available() -> bool:
    paused = _claude_failure["auth"] and time.time() - _claude_failure["at"] < AUTH_PAUSE_SECONDS
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and not paused


def _claude_batch(texts: list[str], lang: str, timeout: float) -> list[str] | None:
    """The batch translated by Claude, "" for any string that lost a brand name; None if Claude could not be used."""
    if not _claude_available():
        return None
    fenced = [_fence(t) for t in texts]
    try:
        import anthropic
        resp = anthropic.Anthropic(timeout=timeout, max_retries=1).messages.create(
            model=os.environ.get("TRANSLATE_CLAUDE_MODEL", CLAUDE_MODEL), max_tokens=16000,
            system=CLAUDE_SYSTEM.replace("{lang}", LANG_NAMES[lang]),
            messages=[{"role": "user", "content": json.dumps(fenced, ensure_ascii=False)}])
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        out = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text))
    except Exception as exc:  # noqa: BLE001 - the page is served either way
        refused = getattr(exc, "status_code", None) in (401, 403) or "credit balance" in str(exc)
        detail = "the key was refused or has no credit" if refused else f"the call failed ({type(exc).__name__})"
        if not _claude_failure["at"] or time.time() - _claude_failure["at"] > 600:
            line = {"level": "error", "service": "page_translate", "message": f"Claude translator failed: {detail}"}
            print(json.dumps(line), flush=True)
        _claude_failure.update(at=time.time(), detail=detail, auth=refused)
        return None
    if not isinstance(out, list) or len(out) != len(texts):
        return None
    _claude_failure.update(at=0.0, detail="", auth=False)
    return [_unfence(t) if isinstance(t, str) and all(k in t for k in _KEEP.findall(f)) else ""
            for f, t in zip(fenced, out, strict=False)]


def _queue_for_claude(lang: str, texts: list[str]) -> None:
    """Hand the sentences Azure could not do to the one background Claude worker; each is asked for once."""
    if not texts or not _claude_available():
        return
    with _lock:
        _queue.setdefault(lang, set()).update(texts)
        if _worker["thread"] is None or not _worker["thread"].is_alive():
            _worker["thread"] = threading.Thread(target=_claude_worker, daemon=True, name="page-translate-claude")
            _worker["thread"].start()


def _claude_worker() -> None:
    while True:
        with _lock:
            lang = next((k for k, v in _queue.items() if v), None)
            if lang is None:
                return
            chunk, size = [], 0
            for s in sorted(_queue[lang]):
                if chunk and (len(chunk) >= 40 or size + len(s) > 12000):
                    break
                chunk.append(s)
                size += len(s)
            _queue[lang].difference_update(chunk)
        result = _claude_batch(chunk, lang, timeout=180.0)
        if result:
            _cache_put(lang, {s: r for s, r in zip(chunk, result, strict=False) if r and r.strip()})
        elif not _claude_available():
            with _lock:
                _queue.clear()                       # no credit or a refused key: the next page view queues them again
            return


def translate_many(strings: list[str], lang: str, budget: float = 8.0) -> tuple[dict[str, str], bool]:
    """{english: translated} for as many of the strings as could be done inside the time budget, and whether that was all of them."""
    if lang not in AZURE_CODES:
        return {}, True
    wanted = list(dict.fromkeys(s for s in strings if needs_translation(s, lang)))
    out = _cache_get(lang, wanted)
    todo = [s for s in wanted if s not in out]
    if not todo or not configured():
        return out, not todo
    deadline = time.time() + budget
    chunks, cur, size = [], [], 0
    for s in todo:
        if cur and (len(cur) >= 80 or size + len(s) > 18000):
            chunks.append(cur)
            cur, size = [], 0
        cur.append(s)
        size += len(s)
    if cur:
        chunks.append(cur)

    def run(chunk: list[str]):
        left = deadline - time.time()
        if left <= 0.5:
            return chunk, None
        return chunk, _azure_batch(chunk, lang, timeout=min(left, 12.0))

    done = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for chunk, result in pool.map(run, chunks):
            if result and len(result) == len(chunk):
                done.update({s: r for s, r in zip(chunk, result) if r and r.strip()})
    _cache_put(lang, done)
    out.update(done)
    if _paused() or not _azure_ready():
        _queue_for_claude(lang, [s for s in todo if s not in out])
    return out, all(s in out for s in wanted)


# -------------------------------------------------------------------------------------------------------------------- the page
_PROTECT = re.compile(
    r"<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>|<!--.*?-->|<textarea\b[^>]*>.*?</textarea\s*>|<pre\b[^>]*>.*?</pre\s*>"
    r"|<code\b[^>]*>.*?</code\s*>|<svg\b[^>]*>.*?</svg\s*>|<noscript\b[^>]*>.*?</noscript\s*>", re.S | re.I)
_NOTRANS = re.compile(
    r"<(td|th|p|span|li|h[1-6]|a|strong|em|b|i|small|button|label|cite|blockquote)\b[^>]*?"
    r"(?:\btranslate=\"no\"|\bclass=\"[^\"]*\bnotranslate\b[^\"]*\"|\blang=\"[a-zA-Z-]+\")[^>]*>.*?</\1\s*>", re.S | re.I)
_TEXT = re.compile(r"(?<=>)([^<>]+)(?=<)")
_ATTR = re.compile(r'(\s(?:alt|title|placeholder|aria-label|aria-description|data-placeholder|data-label))="([^"]*)"', re.I)
_META = re.compile(r"<meta\b[^>]*>", re.I)
_META_KEYS = ("description", "og:title", "og:description", "og:image:alt", "twitter:title", "twitter:description", "twitter:image:alt")
_TOKEN = re.compile(r"\x00(\d+)\x00")
_LD_KEYS = {"name", "description", "text", "headline", "alternativeHeadline", "slogan", "caption", "abstract", "disambiguatingDescription"}


def _ld_strings(node, out: list[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in _LD_KEYS and isinstance(v, str):
                out.append(v)
            elif k not in ("@context", "@type", "url", "@id", "image", "sameAs"):
                _ld_strings(v, out)
    elif isinstance(node, list):
        for v in node:
            _ld_strings(v, out)


def _ld_apply(node, tr: dict[str, str]):
    if isinstance(node, dict):
        return {k: (tr.get(v, v) if k in _LD_KEYS and isinstance(v, str) else (v if k in ("@context", "@type", "url", "@id", "image", "sameAs") else _ld_apply(v, tr)))
                for k, v in node.items()}
    if isinstance(node, list):
        return [_ld_apply(v, tr) for v in node]
    return node


def localize_html(page: str, lang: str, budget: float = 8.0) -> tuple[str, bool]:
    """The page with its words in `lang`, and whether every one of them could be translated."""
    if lang not in AZURE_CODES:
        return page, True
    protected: list[str] = []

    def keep(m: re.Match) -> str:
        protected.append(m.group(0))
        return f"\x00{len(protected) - 1}\x00"

    # structured data is worth translating for search, so it is taken out of the protected scripts first
    ld_blocks: list[tuple[int, object]] = []

    def take_ld(m: re.Match) -> str:
        try:
            data = json.loads(m.group(2))
        except ValueError:
            return m.group(0)
        ld_blocks.append((len(ld_blocks), data))
        return f"<script{m.group(1)}>\x01LD{len(ld_blocks) - 1}\x01</script>"
    page = re.sub(r'<script((?:\s[^>]*)?\btype="application/ld\+json"[^>]*)>(.*?)</script>', take_ld, page, flags=re.S | re.I)

    body = _NOTRANS.sub(keep, page)
    body = _PROTECT.sub(keep, body)

    strings: list[str] = []
    for m in _TEXT.finditer(body):
        for part in _TOKEN.split(m.group(1))[0::2]:
            plain = _html.unescape(part).strip()
            if plain:
                strings.append(re.sub(r"\s+", " ", plain))
    for m in _ATTR.finditer(body):
        strings.append(_html.unescape(m.group(2)).strip())
    for m in _META.finditer(body):
        tag = m.group(0)
        key = re.search(r'(?:name|property)="([^"]+)"', tag)
        val = re.search(r'content="([^"]*)"', tag)
        if key and val and key.group(1) in _META_KEYS:
            strings.append(_html.unescape(val.group(1)).strip())
    ld_strings: list[str] = []
    for _, data in ld_blocks:
        _ld_strings(data, ld_strings)
    tr, complete = translate_many(strings + ld_strings, lang, budget)

    def swap_text(m: re.Match) -> str:
        pieces = _TOKEN.split(m.group(1))
        for i in range(0, len(pieces), 2):
            raw = pieces[i]
            plain = re.sub(r"\s+", " ", _html.unescape(raw).strip())
            if plain and plain in tr:
                lead = raw[: len(raw) - len(raw.lstrip())]
                trail = raw[len(raw.rstrip()):]
                pieces[i] = lead + _html.escape(tr[plain], quote=False) + trail
        out = ""
        for i, p in enumerate(pieces):
            out += p if i % 2 == 0 else f"\x00{p}\x00"
        return out
    body = _TEXT.sub(swap_text, body)
    body = _ATTR.sub(lambda m: f'{m.group(1)}="{_html.escape(tr.get(_html.unescape(m.group(2)).strip(), _html.unescape(m.group(2))), quote=True)}"', body)

    def swap_meta(m: re.Match) -> str:
        tag = m.group(0)
        key = re.search(r'(?:name|property)="([^"]+)"', tag)
        val = re.search(r'content="([^"]*)"', tag)
        if key and val and key.group(1) in _META_KEYS:
            new = tr.get(_html.unescape(val.group(1)).strip())
            if new:
                return tag.replace(val.group(0), f'content="{_html.escape(new, quote=True)}"')
        return tag
    body = _META.sub(swap_meta, body)

    # put the protected pieces back (they may nest inside each other's placeholders, so keep going until none are left)
    for _ in range(4):
        if "\x00" not in body:
            break
        body = _TOKEN.sub(lambda m: protected[int(m.group(1))], body)
    for idx, data in ld_blocks:
        body = body.replace(f"\x01LD{idx}\x01", json.dumps(_ld_apply(data, tr), ensure_ascii=False))
    return body, complete


def localize_text(text: str, lang: str, budget: float = 6.0) -> str:
    """One short message (an error, an email subject) in `lang`; the original if it cannot be translated."""
    out, _ = translate_many([text], lang, budget)
    return out.get(text, text)


def localize_json(data, lang: str, keys=("error", "message", "notice", "detail", "msg"), budget: float = 6.0):
    """The human-readable messages in a JSON answer, translated; everything else is left alone."""
    found: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in keys and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(data)
    if not found:
        return data
    tr, _ = translate_many(found, lang, budget)

    def apply(node):
        if isinstance(node, dict):
            return {k: (tr.get(v, v) if k in keys and isinstance(v, str) else apply(v)) for k, v in node.items()}
        if isinstance(node, list):
            return [apply(v) for v in node]
        return node
    return apply(data)


# ---------------------------------------------------------------------------------------------------- getting every page ready
WARM_HOST = "kauli-warmup.internal"         # the in-process warm-up, which the per-visitor request limit leaves alone
WARM = {"running": False, "done": 0, "total": 0, "errors": 0, "started": 0.0, "last": ""}


def counts() -> dict[str, int]:
    """How many sentences are remembered per language."""
    conn = db.get_conn()
    try:
        return {r["lang"]: r["n"] for r in conn.execute("SELECT lang, COUNT(*) AS n FROM ui_translations GROUP BY lang").fetchall()}
    except Exception:  # noqa: BLE001
        return {}
    finally:
        conn.close()


def warm(asgi_app, langs: tuple[str, ...] | None = None) -> None:
    """Opens every translated public page once (through the app itself), so each is translated and remembered before a visitor or a search
    crawler asks for it. Runs in its own thread; progress is in WARM."""
    import asyncio

    import httpx

    if WARM["running"]:
        return
    WARM.update(running=True, done=0, total=0, errors=0, started=time.time(), last="")

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=asgi_app, client=(WARM_HOST, 0)), base_url="http://warm.local", timeout=90.0) as client:
            xml = (await client.get("/sitemap.xml")).text
            paths = []
            for loc in re.findall(r"<loc>([^<]+)</loc>", xml):
                m = re.match(r"https?://[^/]+(/(?:es|zh|ar|fr|pt|de|hi|ja|ko|sw)/.+)$", loc)
                if m and (not langs or m.group(1).split("/")[1] in langs):
                    paths.append(m.group(1))
            WARM["total"] = len(paths)
            for path in paths:
                try:
                    r = await client.get(path, headers={"User-Agent": "Kauli-warmup"})
                    if r.status_code >= 400:
                        WARM["errors"] += 1
                except Exception:  # noqa: BLE001
                    WARM["errors"] += 1
                WARM["done"] += 1
                WARM["last"] = path

    try:
        asyncio.run(run())
    finally:
        WARM["running"] = False
