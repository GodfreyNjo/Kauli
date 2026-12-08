"""From a button on the pricing page to the account, with the choice already made.

A visitor who presses "Order human review" or "Choose Pro" should not have to choose it again once they are in:
  /start/human            sign up or in, then the order window opens with Human review already selected;
  /start/dub              the same with Full dubbing selected (?tier=human: reviewed dubbing);
  /start/plan/{plan}      sign up or in, then a one-click checkout for that plan: the plan, its price and the way of
                          paying are filled in, one button goes to the payment page, and paying sets the account up
                          (the payment confirmation does that, as it does for any plan payment).
Someone already signed in goes straight to the same place. The destination travels through sign-up as the usual
"next" address, so it works with a password, Google or an emailed link.
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

router = APIRouter()
A = None
HUMAN_URL = "/account?new=1&start=human"
DUB_URL = "/account?new=1&service=dub"
INTERVALS = ("month", "year")


def register(app_module) -> None:
    global A
    A = app_module
    app_module.app.include_router(router)


def _is_client(user) -> bool:
    try:
        return bool(user) and user["role"] == "client" and not user["is_guest"]
    except (KeyError, IndexError):
        return bool(user) and user["role"] == "client"


def plan_url(plan: str, interval: str = "month") -> str:
    return f"/account/billing/start?plan={plan}&interval={interval if interval in INTERVALS else 'month'}"


def _go(request: Request, target: str) -> RedirectResponse:
    """Straight there when signed in as a customer, otherwise through sign-up first."""
    if _is_client(A.current_user(request)):
        return RedirectResponse(target, status_code=303)
    return RedirectResponse("/login?mode=signup&next=" + quote(target, safe=""), status_code=303)


@router.get("/start/human")
def start_human(request: Request):
    return _go(request, HUMAN_URL)


@router.get("/start/dub")
def start_dub(request: Request, tier: str = ""):
    return _go(request, DUB_URL + ("&start=human" if tier == "human" else ""))


@router.get("/start/plan/{plan}")
def start_plan(request: Request, plan: str, interval: str = "month"):
    if plan not in A.billing.PLANS or plan in ("free", "enterprise"):
        return RedirectResponse("/pricing", status_code=303)
    return _go(request, plan_url(plan, interval))


def order_prefill(request: Request) -> dict:
    """Form values the order window starts with because of where the visitor came from: /start/human, or the
    home page's Dubbing card."""
    chosen = {"review_tier": "human"} if request.query_params.get("start") == "human" else {}
    if request.query_params.get("service") == "dub":
        chosen["service_level"] = "dub"
    return chosen


# ------------------------------------------------------------------------------------- the one-click plan checkout
@router.get("/account/billing/start", response_class=HTMLResponse)
def plan_checkout(request: Request, plan: str = "", interval: str = "month", error: str | None = None):
    user = A.current_user(request)
    if not _is_client(user):
        target = plan_url(plan, interval) if plan in A.billing.PLANS else "/account/billing"
        return RedirectResponse("/login?next=" + quote(target, safe=""), status_code=303)
    if plan not in A.billing.PLANS or plan in ("free", "enterprise"):
        return RedirectResponse("/account/billing", status_code=303)
    interval = interval if interval in INTERVALS else "month"
    spec = A.billing.PLANS[plan]
    subscription = A.db.get_subscription_current(user["client_scope_id"])
    return A.templates.TemplateResponse(request, "plan_start.html", {
        "user": user, "plan_key": plan, "plan": spec, "interval": interval, "error": error,
        "yearly_saving": A.billing.yearly_saving_pct(plan),
        "already": A.billing.effective_plan(user, subscription) == plan,
        "paystack_configured": A.billing.paystack_configured(), "mpesa_live": A.billing.mpesa_live(),
        "show_mobile_money": A._mobile_money_ok(request, user),
        "local_hints": {"month": A._local_charge_hint(request, user, float(spec["price_usd"])),
                        "year": A._local_charge_hint(request, user, float(spec["price_usd_year"]))}})
