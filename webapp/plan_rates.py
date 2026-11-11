"""The "from $0.008 a minute" figure, worked out from the plans so the site never quotes a price the plans do not give.

A plan's price divided by the Instant AI minutes it includes is what a minute costs on that plan when the included
minutes are used. The lowest of those, rounded UP to the next thousandth (so it is never below the truth), is the
figure the home page leads with and the order form mentions next to the pay-as-you-go rate.

  from_rate()   "0.008", as text, ready to follow a "$"
  cards()       Pro and Premium as {name, price, minutes, rate}, for the "choose a plan" window on a locked transcript
"""
from __future__ import annotations

import math

from . import billing, pricing_engine

SELF_SERVE = ("pro", "premium")          # Enterprise is a custom rate, so it is not quoted


def from_rate() -> str:
    rates = [billing.PLANS[p]["price_usd"] / billing.PLANS[p]["included_ai_minutes"] for p in SELF_SERVE]
    rates.append(pricing_engine.headline("transcribe"))              # the pay-as-you-go rate counts too, if it is lower
    return f"{math.ceil(min(rates) * 1000) / 1000:.3f}"


def cards() -> list[dict]:
    out = []
    for key in SELF_SERVE:
        plan = billing.PLANS[key]
        minutes = int(plan["included_ai_minutes"])
        out.append({"name": plan["name"], "price": plan["price_usd"], "minutes": f"{minutes:,}",
                    "rate": f"{math.ceil(plan['price_usd'] / minutes * 1000) / 1000:.3f}"})
    return out


def register(app_module) -> None:
    app_module.templates.env.globals["plan_rate_from"] = from_rate
    app_module.templates.env.globals["plan_cards"] = cards
