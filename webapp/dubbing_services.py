"""The dubbing levels Kauli sells, what each includes, what a quote charges and what the work is estimated to cost.

One place, so the public page, the quote builder and the margin shown to staff can never disagree. The two levels a
customer orders on the site (Instant AI, Reviewed) take their price from billing.py. Professional and Studio are sold by
quote: the public page shows no price for them, and the rate here is the one a new quote starts with.

The cost figures are planning estimates: contractor pay comes from pay_model, the rest is estimated, not measured.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import billing, pay_model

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
    summary: str = ""              # one sentence saying what you get


LEVELS = (
    Level("instant", "Instant AI", "Creators publishing often",
          ("AI translation and AI voices", "Subtitles with your dub", "Music and background kept where we can",
           "No human check"), "Usually minutes", False,
          "A dubbed video in minutes, made entirely by AI and labelled that way."),
    Level("reviewed", "Reviewed", "Creators and podcasters",
          ("Everything in Instant AI", "A person checks the translation against the audio",
           "A person checks the timing of the dub", "Corrections before you receive it"),
          "Shown before you pay", False,
          "The AI dub, checked and corrected by a person before you receive it."),
    Level("professional", "Professional", "Brands, training and agencies",
          ("Everything in Reviewed", "A voice chosen for each speaker", "Premium voices, or cloned voices with consent",
           "Delivery notes: tone, laughter, emphasis", "Script adapted to sound natural"),
          "Agreed in your quote", True,
          "Voices cast for each speaker and delivery directed, for work your audience will judge."),
    Level("studio", "Studio", "Film and television",
          ("Everything in Professional", "Line-by-line performance direction", "Human voice actors on request",
           "Separate voice, music and mix tracks", "Dubbing script and subtitles", "A final quality check"),
          "Agreed in your quote", True,
          "A directed dub with separate tracks and scripts, for films, series and long programs."),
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

# what each quoted level is estimated to pay per finished minute: (role, level, difficulty used for the estimate)
_CREW = (("transcriber", 1), ("translator", 1), ("dubbing_editor", 1), ("audio_engineer", 1), ("reviewer", 1),
         ("project_manager", 1))
_HARDNESS = {"professional": ("professional", 0.5, "corporate", "business"),
             "studio": ("studio", 0.7, "film_tv", "studio_client"),
             "studio_actors": ("studio", 0.7, "film_tv", "studio_client")}
_SOFTWARE_PER_MINUTE = {"professional": 0.4, "studio": 0.6, "studio_actors": 0.2}
_STUDIO_AND_DIRECTOR_PER_MINUTE = 11.25              # booking a room and a director for human voice actors
OVERHEAD_AND_REVISIONS = 0.35
_AI_PER_MINUTE = 0.15


def rate(item: str, market: str = "intl") -> float:
    """US dollars per finished minute a quote starts with for this item."""
    if item in QUOTE_RATES:
        return QUOTE_RATES[item]
    return billing.rate_for("dub", market, "ai" if item == "instant" else "human")


def cost_per_minute(item: str) -> float:
    """What a finished minute is estimated to cost us, with overheads and revisions: the crew at the contractor pay
    model's rates, plus software, and for voice actors their fee, the studio and a director."""
    if item in _HARDNESS:
        level, hard, content, client = _HARDNESS[item]
        direct = sum(pay_model.suggest(role, hard, level, content, client) * n for role, n in _CREW)
        direct += _SOFTWARE_PER_MINUTE[item]
        if item == "studio_actors":
            direct += pay_model.FLAT["voice_actor"] + _STUDIO_AND_DIRECTOR_PER_MINUTE
        return direct * (1 + OVERHEAD_AND_REVISIONS)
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
