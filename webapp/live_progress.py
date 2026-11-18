"""The words the order page shows while an order is being made: what it is doing right now, in one word.

The order page (and the window after an order is sent) shows a circle that fills as the order goes on, a short list
(Uploaded, what is happening now, Ready) and one word under the circle. What is happening now is named from the step
the order is really on: Transcribing, Translating or Dubbing (the dub's voice and mix steps both say Dubbing), plus
Preparing, Cleaning up the audio and Finishing up. A step the order does not have is never shown: a transcript never
says Translating or Dubbing.
"""
from __future__ import annotations

from . import ui_text

ACTIVITY = {"prepare": "act_prepare", "clean": "act_clean", "transcribe": "act_transcribe",
            "translate": "act_translate", "voice": "act_dub", "mix": "act_dub", "finalize": "act_finalize"}


def extra(lang: str, steps: list[dict], queued: bool, done: bool) -> dict:
    """The additions to the live state: activity (the current step in a word), plus the fixed words of the panel."""
    current = next((s["key"] for s in steps if s["state"] == "current"), steps[-1]["key"] if steps else "prepare")
    key = "act_queue" if queued else ("live_ready" if done else ACTIVITY.get(current, "act_prepare"))
    t = lambda k: ui_text.translate(lang, k)  # noqa: E731
    return {"activity": t(key), "word": t("live_word_q" if queued else "live_word"), "notify": t("live_notify"),
            "uploaded": t("live_uploaded"), "ready": t("live_ready")}
