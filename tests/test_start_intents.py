"""The pricing page's buttons carry the choice into the account: human review preselected, a plan ready to pay for."""
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401

HUMAN = "/account?new=1&start=human"


def _visitor(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)


def _go(env, path, **kw):
    return env.client.get(path, follow_redirects=False, **kw)


def test_human_review_is_chosen_before_sign_up_and_still_chosen_after(env):
    real = env.app.current_user
    _visitor(env)
    out = _go(env, "/start/human")
    assert out.status_code == 303 and out.headers["location"] == "/login?mode=signup&next=" + quote(HUMAN, safe="")
    env.monkeypatch.setattr(env.app, "current_user", real)
    back = _go(env, "/start/human")
    assert back.status_code == 303 and back.headers["location"] == HUMAN                  # signed in: straight there
    page = env.client.get(HUMAN).text
    assert re.search(r'name="review_tier" value="human"\s+checked', page)
    assert not re.search(r'name="review_tier" value="ai"\s+checked', page)


def test_the_order_form_opens_on_instant_ai_unless_human_review_was_chosen(env):
    page = env.client.get("/account?new=1").text
    assert re.search(r'name="review_tier" value="ai"\s+checked', page)
    assert not re.search(r'name="review_tier" value="human"\s+checked', page)


def test_a_plan_goes_to_sign_up_then_to_its_checkout(env):
    real = env.app.current_user
    _visitor(env)
    target = "/account/billing/start?plan=pro&interval=month"
    out = _go(env, "/start/plan/pro")
    assert out.status_code == 303 and out.headers["location"] == "/login?mode=signup&next=" + quote(target, safe="")
    yearly = _go(env, "/start/plan/premium?interval=year")
    assert "interval%3Dyear" in yearly.headers["location"]
    env.monkeypatch.setattr(env.app, "current_user", real)
    assert _go(env, "/start/plan/pro").headers["location"] == target
    assert _go(env, "/start/plan/free").headers["location"] == "/pricing"                     # not something to buy
    assert _go(env, "/start/plan/enterprise").headers["location"] == "/pricing"               # arranged by hand
    assert _go(env, "/start/plan/nonsense").headers["location"] == "/pricing"


def test_the_plan_checkout_is_filled_in_and_one_press_from_payment(env):
    billing = env.app.billing
    page = env.client.get("/account/billing/start?plan=pro&interval=month").text
    pro = billing.PLANS["pro"]
    assert "Your Pro plan" in page and f"${pro['price_usd']}" in page and f"${pro['price_usd_year']}" in page
    assert 'action="/account/billing/checkout"' in page and 'name="plan" value="pro"' in page
    assert re.search(r'name="interval" value="month"[^>]*checked', page)
    assert re.search(r'name="provider" value="paystack"[^>]*checked', page) or "Unavailable right now" in page
    assert "Continue to payment" in page
    year = env.client.get("/account/billing/start?plan=pro&interval=year").text
    assert re.search(r'name="interval" value="year"[^>]*checked', year)


def test_the_filled_in_form_goes_to_the_payment_page_and_paying_sets_the_plan(env, monkeypatch):
    billing = env.app.billing
    monkeypatch.setattr(billing, "paystack_configured", lambda: True)
    monkeypatch.setattr(billing, "paystack_initialize", lambda *a, **k: {"authorization_url": "https://paystack.test/pay/plan"})
    go = env.client.post("/account/billing/checkout", data={"plan": "pro", "provider": "paystack", "interval": "month"},
                         follow_redirects=False)
    assert go.status_code == 303 and go.headers["location"] == "https://paystack.test/pay/plan"
    conn = env.db.get_conn()
    pay = conn.execute("SELECT * FROM payments WHERE user_id = 'u1' ORDER BY created_at DESC LIMIT 1").fetchone()
    conn.close()
    assert pay["plan"] == "pro" and abs(pay["amount_usd"] - billing.PLANS["pro"]["price_usd"]) < 1e-9
    assert env.app._activate_payment(env.db.get_payment(pay["id"]), "ref-plan", base_url="http://test/")
    sub = env.db.get_subscription_current("u1")
    assert billing.effective_plan(env.db.get_user("u1"), sub) == "pro"                    # paid: the account is set


def test_someone_who_already_has_the_plan_is_told_so(env):
    env.db.set_subscription_plan("u1", "pro", env.app.billing.PLAN_PERIOD_DAYS)
    page = env.client.get("/account/billing/start?plan=pro").text
    assert "already have the Pro plan" in page and "Continue to payment" not in page
    assert _go(env, "/account/billing/start?plan=free").headers["location"] == "/account/billing"


def test_the_checkout_page_needs_a_customer_account(env):
    _visitor(env)
    out = _go(env, "/account/billing/start?plan=pro")
    assert out.status_code == 303 and out.headers["location"].startswith("/login?next=")


def test_the_pricing_page_buttons_use_these_links_and_show_every_price(env):
    _visitor(env)
    page = env.client.get("/pricing").text
    billing = env.app.billing
    assert 'href="/start/human"' in page and 'href="/start/plan/pro"' in page and 'href="/start/plan/premium"' in page
    for plan in ("pro", "premium"):
        spec = billing.PLANS[plan]
        assert f"${spec['price_usd']}" in page and "pz-plan-year" not in page, plan   # monthly here
    assert "Pay only<br>for what you use." in page and "1. Choose a service" in page and "3. See your price" in page


def test_the_billing_tab_keeps_the_plans_out_of_the_way_until_they_are_asked_for(env):
    env.db.set_plan_chosen("u1")
    page = env.client.get("/account/billing").text
    assert "bl2-plans is-collapsed" in page and "data-open-plans" in page          # opened by "Manage plan"
    assert "Billing details" in page and "Usage rates" in page and "No payments yet" in page
    asked = env.client.get("/account/billing?choose_plan=1").text
    assert "bl2-plans is-collapsed" not in asked                                   # a plan was asked for: shown


def test_dubbing_on_the_pricing_page_opens_the_order_window_with_dubbing_chosen(env):
    real = env.app.current_user
    _visitor(env)
    page = env.client.get("/pricing").text
    env.monkeypatch.setattr(env.app, "current_user", real)
    assert 'href="/start/dub"' in page and 'href="/start/dub?tier=human"' in page and 'href="/dubbing/quote"' in page
    assert "How much does dubbing cost?" in page and "per audio-minute, for each language" in page
    assert _go(env, "/start/dub").headers["location"] == "/account?new=1&service=dub"
    assert _go(env, "/start/dub?tier=human").headers["location"] == "/account?new=1&service=dub&start=human"
    form = env.client.get("/account?new=1&service=dub&start=human").text
    assert re.search(r'name="service_level" value="dub"[^>]*\bchecked', form)
    assert re.search(r'name="review_tier" value="human"\s+checked', form)
