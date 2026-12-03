"""The dubbing levels Kauli sells, what each includes, what a quote charges and what the work is estimated to cost.

One place, so the public page, the quote builder and the margin shown to staff can never disagree. The two levels a
customer orders on the site (Instant AI, Reviewed) take their price from billing.py. Professional and Studio are sold by
quote: the public page shows no price for them, and the rate here is the one a new quote starts with.

The cost figures are planning estimates for an East African team, not measured: change COST_* as real figures come in.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import billing

SETUP_FEE_USD = 150.0              # once per series: casting, voice set-up, glossary
SETUP_COST_USD = 40.0
RUSH_PCT = 0.50
MINIMUM_MINUTES = 5.0              # per episode, on quoted levels
DEFAULT_TERMS = ("Half is payable to start and half on delivery. Two rounds of revisions are included. Each further "
                 "language is priced again. Rush delivery costs 50% more. Lip-sync and surround (5.1) mixing are not "
                 "included.")


@dataclass(frozen=True)
class Level:
    key: str
    name: str
    made_for: str
    includes: tuple[str, ...]
    turnaround: str
    quoted: bool                   # sold by quote (a button to the inquiry form) rather than ordered on the site


LEVELS = (
    Level("instant", "Instant AI", "Creators publishing often",
          ("AI translation and AI voices", "Subtitles with your dub", "Music and background kept where we can",
           "No human check"), "Usually minutes", False),
    Level("reviewed", "Reviewed", "Creators and podcasters",
          ("Everything in Instant AI", "A person checks the translation against the audio",
           "A person checks the timing of the dub", "Corrections before you receive it"),
          "Shown before you pay", False),
    Level("professional", "Professional", "Brands, training and agencies",
          ("Everything in Reviewed", "A voice chosen for each speaker", "Premium voices, or cloned voices with consent",
           "Delivery notes: tone, laughter, emphasis", "Script adapted to sound natural"),
          "Agreed in your quote", True),
    Level("studio", "Studio", "Film and television",
          ("Everything in Professional", "Line-by-line performance direction", "Human voice actors on request",
           "Separate voice, music and mix tracks", "Dubbing script and subtitles", "A final quality check"),
          "Agreed in your quote", True),
)
LEVEL_BY_KEY = {level.key: level for level in LEVELS}

# what a quote line can be: key -> (name, level key)
QUOTE_ITEMS = {
    "instant": "Instant AI dubbing",
    "reviewed": "Reviewed dubbing",
    "professional": "Professional dubbing (AI voices)",
    "studio": "Studio dubbing (AI voices)",
    "studio_actors": "Studio dubbing with voice actors",
}
QUOTE_RATES = {"professional": 20.0, "studio": 30.0, "studio_actors": 79.0}

# estimated work for a 24-minute episode: (hours, US dollars an hour)
_ROLES = {
    "professional": {"transcript": (2.0, 12), "adaptation": (3.0, 12), "dub edit": (4.0, 10), "mix": (2.0, 15),
                     "quality check": (1.2, 12), "management": (1.0, 15)},
    "studio": {"transcript": (2.0, 12), "adaptation": (4.0, 12), "dub edit": (6.0, 10), "mix": (3.2, 15),
               "quality check": (1.6, 12), "management": (1.5, 15)},
    "studio_actors": {"transcript": (2.0, 12), "adaptation": (4.0, 12), "dub edit": (4.0, 10), "mix": (3.2, 15),
                      "quality check": (1.6, 12), "management": (1.5, 15)},
}
# software for each; with voice actors also their fees, the studio and a director
_OTHER = {"professional": 10.0, "studio": 15.0, "studio_actors": 5.0 + 360 + 120 + 150}
_EPISODE_MINUTES = 24.0
OVERHEAD_AND_REVISIONS = 0.35
_AI_PER_MINUTE = 0.15


def rate(item: str, market: str = "intl") -> float:
    """US dollars per finished minute a quote starts with for this item."""
    if item in QUOTE_RATES:
        return QUOTE_RATES[item]
    return billing.rate_for("dub", market, "ai" if item == "instant" else "human")


def cost_per_minute(item: str) -> float:
    """What a finished minute is estimated to cost us, with overheads and revisions."""
    if item in _ROLES:
        labour = sum(hours * per_hour for hours, per_hour in _ROLES[item].values())
        return (labour + _OTHER[item]) / _EPISODE_MINUTES * (1 + OVERHEAD_AND_REVISIONS)
    review = billing.human_review_cost_per_min() if item == "reviewed" else 0.0
    return (_AI_PER_MINUTE + review) * (1 + OVERHEAD_AND_REVISIONS)


def billable_minutes(item: str, minutes: float) -> float:
    """Quoted levels have a minimum length per episode."""
    return max(minutes, MINIMUM_MINUTES) if item in QUOTE_RATES else minutes


def totals(lines: list[dict], setup_fee: float = 0.0, rush: bool = False) -> dict:
    """What a quote adds up to, and (for staff only) what the work is estimated to cost and keep."""
    work = cost = 0.0
    for line in lines:
        minutes = billable_minutes(line["item"], line["minutes"]) * line["episodes"]
        line["total"] = round(minutes * line["rate"], 2)
        work += line["total"]
        cost += minutes * cost_per_minute(line["item"])
    rush_fee = round(work * RUSH_PCT, 2) if rush else 0.0
    total = round(work + rush_fee + setup_fee, 2)
    cost += SETUP_COST_USD if setup_fee else 0.0
    return {"work": round(work, 2), "rush_fee": rush_fee, "setup_fee": round(setup_fee, 2), "total": total,
            "cost": round(cost, 2), "margin": round((total - cost) / total * 100) if total else 0}
