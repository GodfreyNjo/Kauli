"""The price of Instant AI, worked out from what it costs us to serve the order, never below our bottom line.

Instead of one flat price per service, each Instant AI order is quoted from the real cost of serving it:

    cost per audio-minute = the speech-recognition provider that will really serve the language
                          + the translation engine (for a translation)
                          + a small overhead (storage, compute, support)
    price per minute      = cost / (1 - card fee - minimum margin), kept between a floor (our lowest price) and
                            a ceiling (the standard price we used to charge for everyone), and rounded UP to the
                            next tenth of a cent

So English, which our cheapest provider serves for a fraction of a cent, comes out at the floor ($0.008). Swahili,
which goes to the quality provider that costs several times more, comes out higher, and still well under the old
standard price. The provider is the one the order will really use: it comes from the same routing the orders use
(app._route_asr_outside), so if a provider is switched off or not configured the price rises by itself rather than
the order being sold at a loss. A provider whose cost we do not know is assumed to cost the dear end of its range
until the real figure is entered on the Providers page, which then reprices everything.

Dubbing is not repriced here: it keeps its standard price (its cost is mostly the voice, a choice the customer
makes). Instant AI is one price in every country: the language and the service decide it, not the place.

  quote(service, lang)   {"rate", "cost", "asr", "mt", "margin", "limited_by"} for one language (None: the lowest)
  rate(service, lang)    just the per-minute rate
  language_rates()       {language: {"transcribe": rate, "translate": rate}} for the order form
  headline(service)      the lowest rate (what "starting at" means)
  money(rate)            a rate as text: $0.008 under ten cents, $0.12 above

Settings (environment): KAULI_PRICE_FLOOR (default 0.008), KAULI_PRICE_OVERHEAD (0.002), KAULI_MIN_MARGIN (one
margin for every service, instead of 0.40 for transcription and 0.50 for translation), KAULI_PRICE_ENGINE=off
(back to the standard prices).
"""
from __future__ import annotations

import math
import os
import time

from . import billing, provider_health

FLOOR_USD = 0.008
OVERHEAD_USD = 0.002
MIN_MARGIN = {"transcribe": 0.40, "translate": 0.50}
ENGINE_SERVICES = tuple(MIN_MARGIN)
# What a provider costs per audio-minute when nobody has entered the real figure yet: the dear end of its range,
# so a quote is never below cost because of a guess. (Planning figures; the Providers page overrides them with
# the real invoices.)
UNKNOWN_COST_USD = {"transkriptor": 0.033, "lara": 0.025, "claude": 0.02}
DEFAULT_UNKNOWN_COST_USD = 0.033
NO_COST_PROVIDERS = ("own", "faster-whisper", "stub", "local")          # our own machines: no bill per minute
CACHE_SECONDS = 60.0
_route_for = None                      # set by register(): language -> the routing chain the orders use
_languages_source = None               # set by register(): the languages the order form offers
_cache: dict = {"at": 0.0, "rates": None}


def _number(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def enabled() -> bool:
    off = os.environ.get("KAULI_PRICE_ENGINE", "").lower() in ("off", "0", "false", "no")
    return not off and _route_for is not None


def margin_for(service: str) -> float:
    return _number("KAULI_MIN_MARGIN", MIN_MARGIN.get(service, 0.40))


def provider_cost(name: str) -> float:
    """Dollars per audio-minute for one provider: the figure staff entered, else the planning figure, else the
    dear default."""
    if name in NO_COST_PROVIDERS:
        return 0.0
    known = provider_health.cost_per_min(name)
    return float(known) if known is not None else UNKNOWN_COST_USD.get(name, DEFAULT_UNKNOWN_COST_USD)


def asr_provider(source_lang: str | None) -> str:
    """The first provider that costs money in the route an order in this language takes. (Our own machines go
    first for some languages, but only when they are confident, so the price is set by the first paid provider
    that stands behind them.)"""
    chain = _route_for(source_lang) if (_route_for and source_lang) else "groq-whisper"
    parts = chain[len("chain:"):].split(",") if chain.startswith("chain:") else [chain]
    return next((p for p in parts if p and p not in NO_COST_PROVIDERS), "faster-whisper")


def _mt_provider() -> str:
    return provider_health.typical_route("translate").get("mt") or "lara"


def quote(service: str, source_lang: str | None = None) -> dict:
    """The per-minute price of Instant AI for one service and language, with how it was worked out."""
    ceiling = float(billing.AI_PRICES[service])
    if service not in ENGINE_SERVICES or not enabled():
        return {"rate": ceiling, "cost": None, "asr": None, "mt": None, "margin": None,
                "limited_by": "standard price"}
    asr = asr_provider(source_lang) if source_lang else "groq-whisper"     # no language: the cheapest route
    mt = _mt_provider() if service == "translate" else None
    cost = provider_cost(asr) + (provider_cost(mt) if mt else 0.0) + _number("KAULI_PRICE_OVERHEAD", OVERHEAD_USD)
    raw = cost / (1.0 - billing.PAYMENT_FEE_RATE - margin_for(service))
    floor = _number("KAULI_PRICE_FLOOR", FLOOR_USD)
    limited_by = "floor" if raw < floor else ("standard price" if raw > ceiling else "cost")
    rate = math.ceil(max(floor, min(raw, ceiling)) * 1000 - 1e-9) / 1000
    return {"rate": rate, "cost": round(cost, 5), "asr": asr, "mt": mt, "limited_by": limited_by,
            "margin": round(1.0 - billing.PAYMENT_FEE_RATE - cost / rate, 4)}


def rate(service: str, source_lang: str | None = None) -> float:
    return quote(service, source_lang)["rate"]


def headline(service: str) -> float:
    """The lowest price Instant AI starts at for this service (the cheapest route)."""
    return rate(service, None)


def language_rates(languages=None) -> dict:
    """{language: {service: rate}} for every language the order form offers, kept for a minute (the Providers
    page changes rarely)."""
    now = time.time()
    if languages is None and _cache["rates"] is not None and now - _cache["at"] < CACHE_SECONDS:
        return _cache["rates"]
    codes = list(languages if languages is not None else (_languages_source() if _languages_source else []))
    out = {code: {svc: quote(svc, code)["rate"] for svc in ENGINE_SERVICES} for code in codes}
    if languages is None:
        _cache.update(at=now, rates=out)
    return out


def money(value: float) -> str:
    """A per-minute price as text: tenths of a cent under ten cents ($0.008), cents otherwise ($0.12)."""
    return f"{value:.3f}" if value < 0.1 else f"{value:.2f}"


def reset() -> None:
    _cache.update(at=0.0, rates=None)


def register(app_module) -> None:
    """Hook the engine to the routing the orders use; give the templates `language_rates()` and a `rate` filter."""
    global _route_for, _languages_source
    _route_for = lambda lang: app_module._route_asr_outside(     # noqa: E731
        "transkriptor", source_lang=lang, free_covered=True)
    _languages_source = lambda: list(app_module.SOURCE_LANGUAGES) + list(app_module.AI_ONLY_LANGUAGES)   # noqa: E731
    env = app_module.templates.env
    env.globals["language_rates"] = language_rates
    env.filters["rate"] = money
