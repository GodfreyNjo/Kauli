"""Do more with a file the customer already sent: translate it, dub it or have a person check it, without uploading it again.

The suggestions come from what the order already is (a transcript can become a translation or a dub; a translation can become a dub or
another language; an Instant AI result can be upgraded to human review) and from what this customer usually orders (their most used
target languages come first). Each one is a single button that creates a normal order from the stored file (see create_order's
reuse_order_id), priced the usual way, so nothing about billing, free minutes or review changes.
"""
from __future__ import annotations

import uuid
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import billing, db

router = APIRouter()
A = None

COMMON_TARGETS = ("en", "sw", "es", "fr", "de", "pt", "ar", "hi", "zh", "it")
# A dub into Chinese, German or Spanish is made human-reviewed with a premium voice: the only way it is sold.
EXTRA_DUB_ADDONS = ["premium_voice", "review_extra"]


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _languages_for(source_lang: str, level: str) -> list[tuple[str, str]]:
    """Target languages Instant AI can produce for this source: dubs only into English and Swahili, translation into any."""
    names = A.LANGUAGE_NAMES
    if level == "dub":
        codes = [c for c in ("en", "sw") if c in names]
    else:
        codes = [c for c in names if c != "ki"]
    return [(c, names[c]) for c in codes if c != source_lang]


def _ranked(codes: list[str], user_id: str) -> list[str]:
    """The customer's own favourite targets first, then their default, then the common ones, then the rest."""
    seen = Counter(o["target_lang"] for o in db.list_orders_for_client(user_id) if o["target_lang"])
    row = db.get_user(user_id)
    default = row["default_target_lang"] if row is not None and "default_target_lang" in row.keys() else None
    prefer = [c for c, _ in seen.most_common()] + ([default] if default else []) + list(COMMON_TARGETS)
    rank = {c: i for i, c in enumerate(dict.fromkeys(prefer))}
    return sorted(codes, key=lambda c: (rank.get(c, 999), c))


def _extra_dub_languages(source: str, market) -> tuple[list[tuple[str, str]], str]:
    """The other dubbing languages the site lists (Chinese, German, Spanish): [(code, name)] and the premium voice they
    are made with. Empty while they are off, the premium voice is not available, or the price is under its floor."""
    if not (A._elevenlabs_configured() and A._extra_review_ok(market, "dub")):
        return [], ""
    voices = A._premium_voices()
    if not voices:
        return [], ""
    names = A.LANGUAGE_NAMES
    return [(c, names[c]) for c in sorted(A._review_extra_languages()) if c != source and c in names], voices[0]["id"]


def _quote(minutes: float, level: str, tier: str, user, subscription, market, source_lang=None, addons=None) -> dict:
    """What this next step would cost THIS customer, worked out the way create_order will charge it: the plan in force, what is left
    of its included minutes this month (Instant AI minutes, or the included human-reviewed minutes for a person's check), any prepaid
    credit, then the per-minute rate for the rest. Returns the breakdown so the page can show its work."""
    plan = billing.effective_plan(user, subscription)
    included_ai = 0.0
    included_human = 0.0
    if billing.allowance_covers(plan, level, tier):
        included_ai = min(minutes, billing.free_minutes_remaining(subscription))
    if billing.human_allowance_covers(plan, level, tier):
        included_human = min(minutes, billing.human_minutes_remaining(subscription, plan))
    included = included_human or included_ai
    credits = 0.0
    if subscription is not None:
        try:
            credits = max(0.0, subscription["wallet_credits"] or 0.0)
        except (KeyError, IndexError):
            credits = 0.0
    cost = billing.order_cost_usd(minutes, level, plan, included, addons=addons, wallet_credits_available=credits,
                                  market=market, review_tier=tier, source_lang=source_lang)
    total = cost["total_usd"]
    covered = total <= 0 and (cost["free_minutes_applied"] > 0 or cost["credits_applied_usd"] > 0)
    # Would a plan the customer is not on make this part of its included minutes? (Said plainly, never as a discount.)
    hint = None
    if not covered and total > 0:
        for key in ("pro", "premium"):
            if key == plan or (plan in ("pro", "premium") and billing.PLANS[key]["price_usd"] <= billing.PLANS[plan]["price_usd"]):
                continue
            spec = billing.PLANS[key]
            if billing.allowance_covers(key, level, tier) and minutes <= spec["included_ai_minutes"] and level != "transcribe":
                hint = {"plan": spec["name"], "price": spec["price_usd"], "minutes": int(spec["included_ai_minutes"])}
                break
    return {
        "usd": total, "included": covered, "plan": plan, "plan_name": "Pay as you go" if plan == "free" else billing.PLANS[plan]["name"],
        "minutes": cost["minutes"], "rate": cost["rate_per_min"], "gross": cost["gross_usd"],
        "included_minutes": cost["free_minutes_applied"], "billable_minutes": cost["billable_minutes"],
        "credits_usd": cost["credits_applied_usd"], "human": bool(included_human), "hint": hint,
    }


def _alt_quote(minutes: float, name: str, user, subscription, market, source: str) -> dict:
    """The price of another dubbing language: human-reviewed with a premium voice, as create_order charges it."""
    q = _quote(minutes, "dub", "human", user, subscription, market, source, addons=EXTRA_DUB_ADDONS)
    return {"name": name, "quote": q, "usd": q["usd"], "included": q["included"]}


def plan_summary(user, subscription) -> dict:
    """The strip at the top of the page: which plan the customer is on and what is left of its included minutes this month."""
    plan = billing.effective_plan(user, subscription)
    credits = 0.0
    if subscription is not None:
        try:
            credits = max(0.0, subscription["wallet_credits"] or 0.0)
        except (KeyError, IndexError):
            credits = 0.0
    return {"name": "Pay as you go" if plan == "free" else billing.PLANS[plan]["name"], "paid": plan != "free",
            "ai_left": round(billing.free_minutes_remaining(subscription), 1), "ai_total": int(billing.plan_included_minutes(plan)),
            "human_left": round(billing.human_minutes_remaining(subscription, plan), 1) if billing.plan_human_minutes(plan) else None,
            "human_total": int(billing.plan_human_minutes(plan)), "covers_translation": billing.allowance_covers(plan, "translate", "ai"),
            "credit_usd": round(billing.credits_to_usd(credits), 2)}


def _card_languages(order, key: str, new_level: str, tier: str, scope, market):
    """The languages a card offers, the customer's usual ones first: (ranked languages, other dubbing languages, voice).
    None when there is nothing to offer, so the card is left out."""
    source = order["source_lang"]
    if new_level == "transcribe":
        return [], [], ""
    if new_level == "dub" and source in A.AI_ONLY_LANGUAGES:
        return None
    if new_level == "translate" and not A._lara_configured():
        return None
    names = {c: n for c, n in _languages_for(source, new_level) if not (key == "another" and c == order["target_lang"])}
    extra, voice_id = _extra_dub_languages(source, market) if new_level == "dub" and tier == "ai" else ([], "")
    names.update(extra)
    if not names:
        return None
    return [(c, names[c]) for c in _ranked(list(names), scope)], extra, voice_id


def suggestions(order, user) -> list[dict]:
    """What this order could become next, each with a price: [{key, title, blurb, level, tier, languages, usd, included, button}]"""
    source = order["source_lang"]
    level = order["service_level"] or "transcribe"
    minutes = float(order["duration_minutes"] or 0.0)
    scope = user["client_scope_id"]
    subscription = db.get_subscription_current(scope)
    market = db.get_billing_market(scope)
    ai_only_source = source in A.AI_ONLY_LANGUAGES
    out: list[dict] = []

    def add(key, title, blurb, new_level, tier, button, icon="translate"):
        if tier == "human" and ai_only_source:
            return                                                  # there is no reviewer for the wider languages
        picked = _card_languages(order, key, new_level, tier, scope, market)
        if picked is None:
            return
        langs, extra, voice_id = picked
        q = _quote(minutes, new_level, tier, user, subscription, market, source)
        alts = {c: _alt_quote(minutes, n, user, subscription, market, source) for c, n in extra}
        if alts:
            blurb = blurb.replace("English or Swahili", A._dub_language_list())
        out.append({"key": key, "title": title, "blurb": blurb, "level": new_level, "tier": tier, "languages": langs,
                    "usd": q["usd"], "included": q["included"], "button": button, "quote": q, "icon": icon,
                    "alts": alts, "voice_id": voice_id})

    if level == "transcribe":
        add("translate", "Translate it", "Get the transcript in another language.", "translate", "ai", "Translate", "translate")
        add("dub", "Dub it", "A spoken version in English or Swahili, in a natural voice.", "dub", "ai", "Dub", "dub")
    elif level == "translate":
        add("another", "Translate into another language", "Same file, another language. No upload needed.", "translate", "ai", "Translate", "translate")
        add("dub", "Turn it into a dub", "Hear it in English or Swahili.", "dub", "ai", "Dub", "dub")
    else:
        add("another", "Translate into another language", "Add a transcript and translation in a language you have not ordered yet.", "translate", "ai", "Translate", "translate")
    if level == "transcribe" and order["review_tier"] == "ai" and not ai_only_source:
        add("review", "Have it checked by a person", "A dedicated editor checks the transcript against your audio.", "transcribe", "human", "Order review", "review")
    return out


@router.get("/account/orders/{order_id}/more")
def more_from_this_file(request: Request, order_id: str):
    user = A.current_user(request)
    if not user or user["role"] != "client":
        return RedirectResponse(f"/login?next=/account/orders/{order_id}/more", status_code=303)
    order = db.get_order(order_id)
    if not order or order["client_id"] != user["client_scope_id"]:
        return HTMLResponse("Order not found.", status_code=404)
    has_file = bool(order["source_youtube_id"]) or (bool(order["audio_path"]) and Path(order["audio_path"]).is_file())
    if order["status"] in ("pending_payment", "failed", "dead_letter") or not has_file:
        return RedirectResponse(f"/account/orders/{order_id}", status_code=303)
    return A.templates.TemplateResponse(request, "repurpose.html", {
        "user": user, "order": order, "cards": suggestions(order, user), "language_names": A.LANGUAGE_NAMES,
        "key_prefix": uuid.uuid4().hex[:12], "plan": plan_summary(user, db.get_subscription_current(user["client_scope_id"])),
    })
