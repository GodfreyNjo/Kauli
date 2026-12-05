"""The plan card at the top of a customer's menu, and the upgrade button at its foot.

The card always shows the plan in force and the Instant AI minutes left this month, with a thin bar. The button shows
only to the account owner, only when there is a self-serve plan above theirs, and only when it is worth asking:
always on Free, and on Pro once a third or less of the month's minutes is left. Premium and Enterprise see no button.
"""
from __future__ import annotations

from . import billing, db

NEXT_PLAN = {"free": "pro", "pro": "premium"}
PRO_NUDGE_SHARE = 1 / 3      # Pro sees the upgrade once this share of its minutes (or less) is left


def sidebar_plan(user) -> dict | None:
    """{plan, name, left, total, used_pct, low, upgrade: {plan, name, url} | None} for a signed-in customer."""
    if not user or user["role"] != "client" or dict(user).get("is_guest"):
        return None
    scope = user["client_scope_id"]
    sub = db.get_subscription_current(scope)
    owner = db.get_user(scope) or user
    plan = billing.effective_plan(owner, sub)
    left = billing.free_minutes_remaining(sub, plan)
    extra = ((sub["bonus_minutes"] or 0.0) + billing._reward_minutes(sub)) if sub is not None else 0.0
    total = max(billing.plan_included_minutes(plan) + extra, left, 1.0)
    share_left = left / total
    nxt = NEXT_PLAN.get(plan)
    worth_asking = nxt and (plan == "free" or share_left <= PRO_NUDGE_SHARE)
    is_owner = scope == user["id"]
    return {"plan": plan, "name": billing.PLANS.get(plan, billing.PLANS["free"])["name"], "left": int(round(left)),
            "total": int(round(total)), "used_pct": round(100 * (1 - share_left)), "low": share_left <= PRO_NUDGE_SHARE,
            "upgrade": ({"plan": nxt, "name": billing.PLANS[nxt]["name"], "url": f"/account/billing/start?plan={nxt}"}
                        if worth_asking and is_owner else None)}
