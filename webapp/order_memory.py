"""The order form remembers what a person chose last time, in a cookie. Clear the cookies: every choice is
back to the default.

When an order is sent, the order form (client_wizard.js) writes one small cookie, `kauli_prefs`, on this
device: the languages, the service, the delivery, the speaker-label and transcript-style choices. It is set
for a year, only on the /account pages, and not at all when the person chose "Necessary only" in the cookie
notice. The next time the form opens, the server reads it (read() below) and starts the form on those
choices. Nothing is kept anywhere else: no account setting, and no record of past orders is used, so
clearing cookies, or the "reset to the defaults" link on the form, brings back the plain defaults.

  - The cookie says which account it belongs to (a short hash of the account id), so two people on one
    browser never see each other's choices.
  - It comes from the browser, so nothing in it is trusted: every value is checked against the real
    options and only ever used to pre-select a field. The order itself is validated when it is sent.
  - Human-reviewed delivery is remembered only after it was chosen twice in a row. One careful order should
    not turn every later quick upload into a human-reviewed one, which costs far more. Instant AI stays
    the starting point otherwise.
  - Extras that cost money (rush, video files, voices) are never remembered: they come from the account's
    Settings, or are chosen again.

  COOKIE        the cookie's name (the order form writes it, so it is also in client_wizard.js)
  owner(user)   which account a cookie belongs to
  read(...)     the starting values for the form, from the request's cookie: {} when there is none, or it
                is not this account's
"""
from __future__ import annotations

import hashlib
import json
from urllib.parse import unquote

COOKIE = "kauli_prefs"
VERBATIM = ("clean_read", "verbatim_light", "verbatim")
TIERS = ("ai", "human")


def owner(user) -> str:
    """A short code for the account, so a cookie left by someone else on a shared browser is ignored."""
    return hashlib.sha256(str(user["id"]).encode("utf-8")).hexdigest()[:10]


def _cookie_data(request, user) -> dict:
    raw = request.cookies.get(COOKIE)
    if not raw or len(raw) > 1000:
        return {}
    try:
        data = json.loads(unquote(raw))
    except ValueError:
        return {}
    return data if isinstance(data, dict) and data.get("o") == owner(user) else {}


def read(request, user, languages, services) -> dict:
    """The form values this person chose last time: only real options, and only what can be pre-selected.
    `languages` is the dict of language codes the form offers, `services` the dict of service levels."""
    data = _cookie_data(request, user)

    def text(key: str) -> str:                       # anything that is not plain text counts as not there
        value = data.get(key)
        return value if isinstance(value, str) else ""

    out: dict[str, str] = {}
    if text("s") in languages:
        out["source_lang"] = text("s")
    if text("t") in languages or text("t") == "same":
        out["target_lang"] = text("t")
    if text("v") in services:
        out["service_level"] = text("v")
    history = data["h"] if isinstance(data.get("h"), list) else []
    if [t for t in history if isinstance(t, str) and t in TIERS][-2:] == ["human", "human"]:
        out["review_tier"] = "human"                 # twice in a row; otherwise the start stays Instant AI
    if data.get("sp") == 1:
        out["instr_speaker_ids"] = "1"
    if text("vb") in VERBATIM:
        out["instr_verbatim_level"] = text("vb")
    return out


def register(app_module) -> None:
    app_module.templates.env.globals["prefs_owner"] = owner
    app_module.templates.env.globals["prefs_cookie"] = COOKIE
