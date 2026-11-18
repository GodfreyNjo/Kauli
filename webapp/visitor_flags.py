"""The flags under the home page headline follow where the visitor is: the languages they are most likely to use.

Someone in Singapore sees English, Chinese, Malay and Tamil; someone in China sees Chinese, English, Japanese and
Korean; someone in Kenya sees Kiswahili, English, French and Arabic. Anyone else (and anyone whose country is not
known) sees the usual set. The country comes from the network's cf-ipcountry header. Only languages Kauli really
supports are listed, each flag is a different one (so two languages of one country never show the same flag twice),
and nothing here changes what is offered: the flags only say "your language is here too".
A language with no safe flag (Chinese for a visitor in Taiwan) shows its own name in a round badge instead.
"""
from __future__ import annotations

# The flag image for a language: the CSS class (flag-xx, in style.css) of the country it is most linked with.
FLAG = {
    "en": "flag-en", "sw": "flag-ke", "ki": "flag-ke", "fr": "flag-fr", "es": "flag-es", "ar": "flag-sa",
    "pt": "flag-pt", "de": "flag-de", "zh": "flag-cn", "yue": "flag-hk", "ja": "flag-jp", "ko": "flag-kr",
    "ms": "flag-my", "ta": "flag-in", "hi": "flag-in", "id": "flag-id", "vi": "flag-vn", "th": "flag-th",
    "tl": "flag-ph", "tr": "flag-tr", "ru": "flag-ru", "it": "flag-it", "nl": "flag-nl", "pl": "flag-pl",
    "uk": "flag-ua", "ur": "flag-pk", "bn": "flag-bd",
}
GLYPH = {"zh": "中", "yue": "粵"}          # what the round badge says when there is no flag

DEFAULT = ["en", "sw", "ki", "fr", "es", "ar", "pt", "de"]

# country code -> the languages to show, most likely first
REGIONS = {
    "CN": ["zh", "en", "ja", "ko", "yue", "ms", "vi", "th"],
    "HK": ["yue", "zh", "en", "ja", "ko", "vi", "th", "tl"],
    "MO": ["yue", "zh", "en", "ja", "ko", "vi", "th", "tl"],
    "TW": ["zh", "en", "ja", "ko", "vi", "th", "id", "tl"],
    "SG": ["en", "zh", "ms", "ta", "id", "vi", "th", "tl"],
    "MY": ["ms", "en", "zh", "ta", "id", "th", "vi", "tl"],
    "ID": ["id", "en", "zh", "ja", "ko", "ms", "ar", "hi"],
    "VN": ["vi", "en", "zh", "ja", "ko", "th", "id", "ms"],
    "TH": ["th", "en", "zh", "ja", "ko", "vi", "ms", "id"],
    "PH": ["tl", "en", "zh", "ja", "ko", "es", "ar", "id"],
    "JP": ["ja", "en", "zh", "ko", "vi", "id", "th", "tl"],
    "KR": ["ko", "en", "ja", "zh", "vi", "th", "id", "tl"],
    "IN": ["hi", "en", "ur", "bn", "ar", "ms", "id", "fr"],
    "PK": ["ur", "en", "ar", "hi", "bn", "tr", "fa", "zh"],
    "BD": ["bn", "en", "hi", "ur", "ar", "ms", "id", "zh"],
    "KE": ["sw", "en", "fr", "ar", "pt", "es", "de", "it"],
    "TZ": ["sw", "en", "fr", "ar", "pt", "es", "de", "it"],
    "UG": ["sw", "en", "fr", "ar", "pt", "es", "de", "it"],
    "NG": ["en", "fr", "ar", "sw", "pt", "es", "de", "it"],
    "DE": ["de", "en", "tr", "ru", "fr", "es", "it", "pl"],
    "AT": ["de", "en", "tr", "it", "fr", "es", "pl", "ru"],
    "CH": ["de", "fr", "it", "en", "es", "pt", "tr", "ru"],
    "FR": ["fr", "en", "ar", "es", "de", "pt", "it", "nl"],
    "BE": ["nl", "fr", "en", "de", "es", "ar", "it", "pt"],
    "NL": ["nl", "en", "de", "fr", "es", "ar", "tr", "pt"],
    "IT": ["it", "en", "fr", "es", "de", "ar", "pt", "ru"],
    "ES": ["es", "en", "fr", "pt", "de", "ar", "it", "nl"],
    "MX": ["es", "en", "pt", "fr", "de", "it", "ja", "zh"],
    "CO": ["es", "en", "pt", "fr", "de", "it", "ja", "zh"],
    "AR": ["es", "en", "pt", "fr", "de", "it", "ja", "zh"],
    "CL": ["es", "en", "pt", "fr", "de", "it", "ja", "zh"],
    "PE": ["es", "en", "pt", "fr", "de", "it", "ja", "zh"],
    "BR": ["pt", "en", "es", "fr", "de", "it", "ja", "ko"],
    "PT": ["pt", "en", "es", "fr", "de", "it", "nl", "ar"],
    "TR": ["tr", "en", "ar", "de", "ru", "fr", "es", "it"],
    "RU": ["ru", "en", "uk", "tr", "zh", "de", "fr", "es"],
    "UA": ["uk", "en", "ru", "pl", "de", "fr", "es", "tr"],
    "PL": ["pl", "en", "de", "uk", "ru", "fr", "es", "it"],
    "SA": ["ar", "en", "ur", "hi", "tl", "fr", "tr", "id"],
    "AE": ["ar", "en", "hi", "ur", "tl", "fr", "ru", "zh"],
    "EG": ["ar", "en", "fr", "tr", "de", "es", "it", "ru"],
    "MA": ["ar", "fr", "en", "es", "pt", "de", "it", "tr"],
}

def codes_for(country: str | None) -> list[str]:
    """The language codes to show a visitor from this country (2 letters, any case); the usual set when unknown."""
    key = (country or "").strip().upper()
    return list(REGIONS.get(key) or DEFAULT)


def for_country(country: str | None, names: dict, limit: int = 8) -> list[dict]:
    """[{code, name, flag, glyph}] for the home page: only languages Kauli supports, one flag per country, at most
    `limit`. A language with no flag gets a round badge with its own character."""
    shown, used = [], set()
    key = (country or "").strip().upper()
    for code in codes_for(country):
        if code not in names:
            continue
        flag = FLAG.get(code, "")
        if key == "TW" and code == "zh":
            flag = ""                                    # no flag for Chinese here: a badge with the character instead
        if not flag and code not in GLYPH:
            continue                                     # no flag and no character to show: leave it out
        if flag and flag in used and key in REGIONS:     # a second language of one country: skip (usual set keeps both)
            continue
        used.add(flag)
        shown.append({"code": code, "name": names[code], "flag": flag, "glyph": GLYPH.get(code, "")})
        if len(shown) >= limit:
            break
    return shown


def for_request(request, names: dict, limit: int = 8) -> list[dict]:
    """The flags for this visitor: their country from the network header, or ?flags=SG to look at another one."""
    country = request.query_params.get("flags") or request.headers.get("cf-ipcountry") or ""
    return for_country(country if len(country) == 2 else None, names, limit)
