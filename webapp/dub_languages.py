"""One dub into several languages: the languages ticked under "Also dub into" in the order window.

Each language is its own order, made from the same file (linked, never uploaded again) with the same choices, and
priced, paid, reviewed and delivered like any order. Their idempotency keys are the first order's with "+<language>"
added, so pressing Submit twice never makes them twice, and the pay page lists them together
(db.get_language_siblings).
"""
from __future__ import annotations

import re
from html import unescape
from urllib.parse import quote

from fastapi.responses import RedirectResponse

MAX_MORE = 4


def _why_not(made) -> str:
    """The reason create_order gave for refusing, from the order form it shows again."""
    found = re.search(rb'class="error"[^>]*>(.*?)</p>', getattr(made, "body", b"") or b"", flags=re.S)
    return unescape(re.sub(r"<[^>]+>", "", found.group(1).decode()).strip()) if found else ""


def _one_more(fields: dict, first_id: str, code: str) -> str | None:
    """Orders the dub into one more language. Returns None when it was made, otherwise why it was not."""
    from . import app as web                              # create_order lives there; imported late (app imports this)
    key = str(fields.get("idempotency_key") or "").strip()
    call = {**fields, "target_lang": code, "more_target_langs": [], "reuse_order_id": first_id, "audio": None,
            "upload_key": "", "youtube_url": "", "style_guide": None, "idempotency_key": f"{key}+{code}" if key else ""}
    try:
        made = web.create_order(**call)
    except web.ApiOrderError as exc:
        return str(exc)
    return None if isinstance(made, RedirectResponse) else _why_not(made)


def order_the_rest(fields: dict, first_id: str, target_lang: str, where: str) -> RedirectResponse:
    """After the first order is made: one more order for each other language ticked. Returns where the customer goes,
    the first order or its payment page as before, told about any language that could not be ordered and why."""
    from .app import LANGUAGE_NAMES
    more = fields.get("more_target_langs")
    langs = [c for c in dict.fromkeys(more if isinstance(more, list) else [])
             if isinstance(c, str) and c in LANGUAGE_NAMES and c != target_lang][:MAX_MORE]
    if not langs or fields.get("service_level") != "dub":
        return RedirectResponse(where, status_code=303)
    refused = []
    for code in langs:
        why = _one_more(fields, first_id, code)
        if why is not None:
            refused.append(f"{LANGUAGE_NAMES[code]} ({why})" if why else LANGUAGE_NAMES[code])
    if refused:
        where += ("&" if "?" in where else "?") + "notice=" + quote("Not ordered: " + "; ".join(refused))
    return RedirectResponse(where, status_code=303)
