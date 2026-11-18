"""The price of Instant AI is worked out from what the order costs to serve, and never goes below the bottom line."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import billing, pricing_engine  # noqa: E402

STATIC = Path(__file__).parent.parent / "webapp" / "static"


def _groq(env, on=True):
    """With a low-cost provider connected (as on the live site) or without one."""
    if on:
        env.monkeypatch.setenv("GROQ_API_KEY", "g")
    else:
        env.monkeypatch.delenv("GROQ_API_KEY", raising=False)
    pricing_engine.reset()


def test_a_widely_spoken_language_starts_at_the_floor_and_a_costly_one_costs_more(env):
    _groq(env)
    english, swahili = pricing_engine.quote("transcribe", "en"), pricing_engine.quote("transcribe", "sw")
    assert english["rate"] == 0.008 and english["limited_by"] == "floor" and english["asr"] == "groq-whisper"
    assert swahili["asr"] == "transkriptor" and 0.008 < swahili["rate"] < billing.AI_PRICES["transcribe"]
    assert pricing_engine.headline("transcribe") == 0.008


def test_every_quote_meets_the_minimum_margin_after_the_card_fee(env):
    _groq(env)
    for language, rates in pricing_engine.language_rates().items():
        for service in pricing_engine.ENGINE_SERVICES:
            q = pricing_engine.quote(service, language)
            assert q["rate"] == rates[service]
            assert q["rate"] <= billing.AI_PRICES[service]                  # never dearer than the standard price
            if q["limited_by"] != "standard price":
                assert q["margin"] >= pricing_engine.margin_for(service) - 1e-3, (language, service, q)
            assert q["rate"] * (1 - billing.PAYMENT_FEE_RATE) > q["cost"], (language, service)   # never below cost


def test_the_price_rises_by_itself_when_the_cheap_provider_is_not_there(env):
    _groq(env, on=False)
    without = pricing_engine.quote("transcribe", "en")
    _groq(env, on=True)
    with_groq = pricing_engine.quote("transcribe", "en")
    assert without["asr"] == "transkriptor" and without["rate"] > with_groq["rate"] == 0.008


def test_a_provider_whose_cost_is_unknown_is_assumed_to_cost_the_dear_end(env):
    _groq(env, on=False)
    assert pricing_engine.provider_cost("transkriptor") == pricing_engine.UNKNOWN_COST_USD["transkriptor"] == 0.033
    q = pricing_engine.quote("transcribe", "sw")
    assert q["cost"] >= 0.033 and q["rate"] * (1 - billing.PAYMENT_FEE_RATE) > q["cost"]


def test_the_real_cost_entered_on_the_providers_page_reprices_everything(env):
    _groq(env, on=False)
    before = pricing_engine.quote("transcribe", "sw")["rate"]
    env.monkeypatch.setattr(pricing_engine.provider_health, "cost_per_min", lambda name: 0.010)
    after = pricing_engine.quote("transcribe", "sw")["rate"]
    assert after < before and after >= pricing_engine.FLOOR_USD


def test_translation_adds_the_translation_engine_and_dubbing_keeps_its_standard_price(env):
    _groq(env)
    translate = pricing_engine.quote("translate", "en")
    assert translate["mt"] and translate["rate"] > pricing_engine.quote("transcribe", "en")["rate"]
    assert translate["rate"] < billing.AI_PRICES["translate"]
    assert pricing_engine.rate("dub", "en") == billing.AI_PRICES["dub"] == 0.80       # its cost is mostly the voice


def test_the_settings_can_be_tuned_without_touching_code(env):
    _groq(env)
    env.monkeypatch.setenv("KAULI_PRICE_FLOOR", "0.010")
    assert pricing_engine.rate("transcribe", "en") == 0.010
    env.monkeypatch.setenv("KAULI_MIN_MARGIN", "0.90")                                 # a very demanding margin
    assert pricing_engine.rate("transcribe", "en") > 0.010
    env.monkeypatch.setenv("KAULI_PRICE_ENGINE", "off")
    assert pricing_engine.rate("transcribe", "en") == billing.AI_PRICES["transcribe"]  # back to the standard prices


def test_the_price_is_rounded_up_so_the_margin_is_never_rounded_away():
    assert pricing_engine.money(0.008) == "0.008" and pricing_engine.money(0.0629) == "0.063"
    assert pricing_engine.money(0.12) == "0.12" and pricing_engine.money(0.8) == "0.80"
    assert pricing_engine.money(1.79) == "1.79"


def test_human_review_and_the_other_markets_are_not_touched(env):
    _groq(env)
    assert billing.rate_for("transcribe", "intl", "human", "en") == 1.79
    assert billing.rate_for("transcribe", "ea", "human", "en") == 0.60
    assert billing.rate_for("transcribe", "intl", "ai", "en") == billing.rate_for("transcribe", "ea", "ai", "en")
    assert billing.rate_for("transcribe", "legacy", "ai", "en") == 0.008      # one price, wherever you are


def test_an_order_is_charged_the_rate_for_its_language_and_the_rate_is_frozen_on_it(env):
    _groq(env)
    english = billing.order_cost_usd(100, "transcribe", "free", 30.0, market="intl", review_tier="ai", source_lang="en")
    swahili = billing.order_cost_usd(100, "transcribe", "free", 30.0, market="intl", review_tier="ai", source_lang="sw")
    assert english["rate_per_min"] == 0.008 and english["total_usd"] == round(70 * 0.008, 2)
    assert swahili["rate_per_min"] > english["rate_per_min"] and swahili["total_usd"] > english["total_usd"]
    assert json.loads(json.dumps(english))["rate_per_min"] == 0.008


def test_the_order_form_is_given_the_price_of_every_language(env):
    _groq(env)
    page = env.client.get("/account").text
    found = re.search(r'<script type="application/json" id="language-rates">(.*?)</script>', page, re.S)
    rates = json.loads(found.group(1))
    assert rates["en"]["transcribe"] == 0.008 and rates["sw"]["transcribe"] > 0.008
    assert rates["en"]["translate"] < billing.AI_PRICES["translate"]
    js = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert "LANGUAGE_RATES[spoken]" in js and "formatRate(" in js and "n.toFixed(3)" in js


def test_the_site_says_the_same_lowest_price_everywhere(env):
    _groq(env)
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    assert "Starting at $0.008" in env.client.get("/").text
    home = env.client.get("/pricing").text                            # the full price list
    assert 'data-ai="0.008"' in home
    assert '<span class="pz-from">from</span>' in home and 'data-payg="0.0080"' in home
    estimator = re.sub(r"<script.*?</script>", "", home, flags=re.S).split('id="pz"')[1].split('id="pz-plans"')[0]
    assert "$0.12" not in estimator
    page = env.client.get("/transcribe/spanish").text
    assert "$0.008" in page and "$0.12" not in page


def test_receipts_and_the_price_sentence_print_the_small_rate_correctly(env):
    _groq(env)
    cost = billing.order_cost_usd(100, "transcribe", "free", 30.0, market="intl", review_tier="ai", source_lang="en")
    order = {"service_level": "transcribe", "review_tier": "ai", "cost_breakdown_json": json.dumps(cost)}
    lines = env.app._order_receipt_line_items(order)
    assert lines and "$0.008/min" in json.dumps(lines, ensure_ascii=False)             # not "$0.01"
    sentence = env.app._price_explanation(cost)["sentence"]
    assert sentence == "100.0 min - 30.0 free = 70.0 min x $0.008 = $0.56"


# ---------------------------------------------------------------- tiny charges and plan members
def test_a_tiny_unlock_charges_exactly_the_order_price(env, wav_bytes):
    from test_plan_gate import _ready_order, _unchoose
    order = _ready_order(env, wav_bytes)
    _unchoose(env)
    env.monkeypatch.setattr(env.app, "_unlock_price", lambda o: 0.37)  # a short recording
    charge = env.app._free_plan_charge("u1", order["id"])
    assert charge["price"] == 0.37 and charge["amount"] == 0.37         # no minimum card payment
    page = env.client.get(f"/account/orders/{order['id']}").text
    assert "Pay $0.37 and open this transcript" in page and "smallest card payment" not in page
    payment_id = env.app.billing.new_reference()
    env.db.create_payment(payment_id, "u1", "free", 0.37, None, "USD", "paystack", order_id=order["id"],
                          meta='{"kind": "preview_unlock"}')
    assert env.app._activate_payment(env.db.get_payment(payment_id), "ref-unlock")
    assert not env.db.get_order(order["id"])["is_free_preview"]                      # the transcript is open
    assert env.db.wallet_credits_remaining("u1") < 1e-6                              # and nothing left over


def test_nothing_is_asked_for_when_there_is_nothing_to_pay():
    from webapp import unlock_payments
    assert unlock_payments.charge_amount(0.0, 0.01) == 0.0
    assert unlock_payments.charge_amount(0.37, 0.01) == 0.37 and unlock_payments.charge_amount(0.004, 0.01) == 0.01


def test_a_plan_member_sees_the_included_minutes_left_not_an_estimated_price(env):
    free = env.client.get("/account").text
    assert 'data-plan-paid="0"' in free and 'id="price-plan-row"' in free and 'id="price-total-row"' in free
    env.db.set_subscription_plan("u1", "pro", None)
    page = env.client.get("/account").text
    minutes = int(billing.PLANS["pro"]["included_ai_minutes"])
    assert 'data-plan-paid="1"' in page and f'data-plan-minutes="{minutes}"' in page
    js = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    body = js[js.index("function paintPlanMinutes"):js.index("function bindPlanMinutes")]
    assert 'kT("Included minutes left after this order")' in body and 'kT("Charged beyond your plan")' in body
    assert 'data.dataset.planPaid !== "1"' in body                                  # pay as you go keeps its estimate
    assert 'service.value !== "dub"' in body and 'tier.value === "ai"' in body  # only Instant AI uses the minutes
    assert "charged > 0.004" in body  # shown only if it is real
    assert "bindPlanMinutes();" in js


def test_the_billing_page_is_laid_out_as_the_mockup_with_the_longer_wording_kept(env):
    env.db.set_plan_chosen("u1")
    env.db.set_subscription_plan("u1", "premium", None)
    page = env.client.get("/account/billing").text
    assert 'class="ds-pill ok bl-active">Active<' in page and ">Manage plan<" in page
    assert ">View billing history<" in page
    assert "Usage this month" in page and "Billing details" in page and "Included minutes left" in page
    assert page.count('class="pl-more"') == 4 and page.count("Everything included") == 4
    assert page.count("pl-ribbon") == 1 and "Most popular" in page                         # on Premium only
    assert "Email us</a>" in page and "Close your account</a>" in page
    assert "$0.12" not in page.split('id="change-plan"')[1].split("Usage rates")[0]  # pay as you go starts low


def test_billing_is_a_dashboard_with_the_plans_folded_away_until_asked_for(env):
    env.db.set_plan_chosen("u1")
    env.db.set_subscription_plan("u1", "pro", 30)
    page = env.client.get("/account/billing").text
    assert 'class="bl3-top"' in page and 'class="bl3-mid"' in page and "Plans &middot; Payments &middot; Usage" in page
    marks = ('id="bl-plan"', 'id="bl-usage"', 'aria-labelledby="bd-title"', 'id="usage-rates"')
    order = [page.index(m) for m in marks]
    assert order == sorted(order)
    for tab in ("Billing and plans", "Payments and receipts", "Usage and spending"):
        assert f">{tab}</a>" in page, tab
    assert "Four plans for different needs." in page and page.count('<article class="bl2-mp') == 4
    assert "Most popular" in page
    assert '<details class="bl2-all" id="change-plan">' in page
    assert "Compare plans and see everything included" in page and "data-open-plans" in page
    assert "2,500 minutes" in page and "Renews " in page and "Included minutes left" in page
    unplanned = env.client.get("/account/billing?choose_plan=1").text
    assert '<details class="bl2-all" id="change-plan" open>' in unplanned     # a plan was asked for: open
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".bl3-top { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 0.95fr) minmax(0, 1.15fr);" in css


def test_minutes_left_follow_the_plan_the_page_shows_and_the_bar_shows_what_is_left(env):
    from webapp import billing
    row = {"minutes_used_this_period": 40.0, "bonus_minutes": 10.0, "plan": "free", "status": "active",
           "current_period_end": None}
    assert billing.free_minutes_remaining(row) == 0.0                      # the free plan's own allowance is used up
    enterprise = billing.plan_included_minutes("enterprise")
    assert billing.free_minutes_remaining(row, "enterprise") == enterprise + 10 - 40
    page = env.client.get("/account/billing").text
    assert 'billing-progress-fill" style="width: 100' in page          # nothing used: full bar, like the 100% beside it
