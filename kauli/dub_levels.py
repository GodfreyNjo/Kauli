"""The three levels of care a customer can ask for on a dub, and what an editor does at each.

Light, Standard and Premium follow the review levels used across the dubbing industry. The abilities table decides
which tools KeDApp offers on a job (the editor never offers a Premium-only tool such as emotion tags on a Standard
job), and the checklists are what the editor sees in the Review panel while working.
"""
from __future__ import annotations

LEVELS = ("light", "standard", "premium")
DEFAULT_LEVEL = "standard"

LABELS = {"light": "Light review", "standard": "Standard review", "premium": "Premium review / adaptation"}

# What each level asks of the editor. True = required, "if unclear" = only when the speech cannot be understood.
ABILITIES = [
    ("translation", "Translation accuracy and consistency", {"light": True, "standard": True, "premium": True}),
    ("speech_rate", "Adjust speech rate", {"light": "if unclear", "standard": True, "premium": True}),
    ("lip_sync", "Lip-sync alignment", {"light": False, "standard": True, "premium": True}),
    ("audio_clarity", "Fix audio clarity and timing issues", {"light": False, "standard": True, "premium": True}),
    ("adapt_translation", "Adapt the translation for sync and flow",
     {"light": False, "standard": False, "premium": True}),
    ("lip_match", "Precise lip-match (pauses, expressions)", {"light": False, "standard": False, "premium": True}),
    ("pacing", "Fine-tune pacing for a seamless feel", {"light": False, "standard": False, "premium": True}),
    ("emotion", "Add emotional tone tags", {"light": False, "standard": False, "premium": True}),
]

CHECKLISTS = {
    "light": [
        "Make sure the translation is accurate and consistent with the source.",
        "Lip movement does not need to match precisely.",
        "Adjust the speech rate only if it is too fast or too slow to be understood.",
    ],
    "standard": [
        "Make sure the translation is accurate and consistent with the source.",
        "Adjust timing and phrasing so lip movement lines up as closely as possible.",
        "Adjust the speech rate for a natural delivery.",
        "Correct audio issues that affect clarity or timing.",
    ],
    "premium": [
        "Make sure the translation is accurate and consistent with the source.",
        "Match lip movement precisely, especially during pauses and key expressions.",
        "Adjust the translation as needed to improve synchronization and naturalness.",
        "Fine-tune speech rate and pacing for a seamless viewing experience.",
        "Add emotional nuance to reflect the tone and intent of the original performance.",
    ],
}


def normalise(level: str | None) -> str:
    level = (level or "").strip().lower()
    return level if level in LEVELS else DEFAULT_LEVEL


def level_for_order(review_tier: str | None, addons: set[str] | None = None) -> str:
    """The level an order asks for: a studio order, or one with the premium-voice and extra-review add-ons, is
    Premium."""
    if review_tier == "studio" or {"premium_voice", "review_extra"} <= (addons or set()):
        return "premium"
    return DEFAULT_LEVEL


def allows(level: str, ability: str) -> bool:
    for key, _label, by_level in ABILITIES:
        if key == ability:
            return bool(by_level.get(normalise(level)))
    return False


def table() -> list[dict]:
    """The abilities table as rows for the page: label and what each level asks."""
    return [{"key": key, "label": label, "levels": by_level} for key, label, by_level in ABILITIES]
