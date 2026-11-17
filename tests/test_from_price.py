"""The home page leads with the lowest price a plan works out to per Instant AI minute, and never claims less."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401


def _home(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)         # the home page for a visitor
    return env.client.get("/").text


def _pricing(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)         # the full price list: /pricing
    return env.client.get("/pricing").text


def test_the_home_page_says_starting_at_the_lowest_rate_and_says_where_it_applies(env):
    from webapp import billing
    page = _home(env)
    rates = [billing.PLANS[p]["price_usd"] / billing.PLANS[p]["included_ai_minutes"] for p in ("pro", "premium")]
    shown = float(re.search(r"<b>Starting at \$(0\.\d+)</b>", page).group(1))
    assert shown >= min(rates)                                     # never below the truth
    assert shown - min(rates) < 0.001                              # rounded up to the next thousandth only
    assert f"starting at ${shown:.3f} a minute" in page            # the search-result description says the same
    assert (f"Instant AI transcription starts at ${shown:.3f} a minute; "
            "the exact rate for your language is shown before you order") in _pricing(env)


def test_each_plan_card_shows_what_its_minutes_work_out_to(env):
    page = _pricing(env)
    assert "About $0.008 per Instant AI minute" in page
    assert page.count("per Instant AI minute") == 2                # Pro and Premium; Enterprise is a custom rate


def test_the_hero_has_no_small_print_line_under_its_buttons(env):
    assert "tk-hero-note" not in _home(env)


def test_the_order_summary_keeps_the_real_rate_and_shows_the_plan_rate_beside_it_for_pay_as_you_go(env):
    from webapp import billing, plan_rates
    page = env.client.get("/account").text
    assert "pricing-plan-hint" in page and f"${plan_rates.from_rate()}/min" in page
    assert "The price above is pay as you go" in page                  # the estimate stays the amount charged
    assert billing.AI_PRICES["transcribe"] > float(plan_rates.from_rate())   # the two can never be confused


def test_a_person_on_a_paid_plan_is_not_pointed_at_plans_they_already_have(env):
    env.db.set_subscription_plan("u1", "pro", None)
    assert "pricing-plan-hint" not in env.client.get("/account").text


def test_the_from_rate_is_never_below_what_the_cheapest_plan_gives():
    from webapp import billing, plan_rates
    plans = [billing.PLANS[p] for p in plan_rates.SELF_SERVE]
    cheapest = min(p["price_usd"] / p["included_ai_minutes"] for p in plans)
    shown = float(plan_rates.from_rate())
    assert shown >= cheapest and shown - cheapest < 0.001


# ---------------------------------------------------------------- the monthly-volume slider
def test_the_slider_is_fed_the_real_prices_and_the_standard_rate_beyond_a_plan(env):
    env.monkeypatch.setenv("KAULI_PRICE_ENGINE", "off")             # standard prices
    from webapp import billing
    page = _pricing(env)
    assert 'id="pv"' in page and 'type="range"' in page
    assert f'data-payg="{billing.AI_PRICES["transcribe"]:.4f}"' in page      # beyond a plan: $0.12, not $0.008
    for plan in ("pro", "premium"):
        spec = billing.PLANS[plan]
        assert f'{int(spec["included_ai_minutes"])}' in page and f'{spec["price_usd"]}' in page


def test_the_slider_arithmetic_matches_the_billing_rules_for_a_heavy_month():
    from webapp import billing
    rate, minutes = billing.AI_PRICES["transcribe"], 100 * 60                     # 100 hours
    payg = (minutes - billing.FREE_MINUTES_PER_MONTH) * rate
    pro = billing.PLANS["pro"]["price_usd"] + (minutes - billing.PLANS["pro"]["included_ai_minutes"]) * rate
    premium = billing.PLANS["premium"]["price_usd"]                                # 6,000 minutes fit inside 6,500
    assert premium < pro < payg and round(premium, 2) == 49
    js = (Path(__file__).parent.parent / "webapp" / "static" / "plan_slider.js").read_text(encoding="utf-8")
    assert "Math.max(0, minutes - plans.pro.min) * rate" in js and "Math.max(0, minutes - free) * rate" in js
    assert "Math.max(0, minutes - plans.prem.min) * rate" in js


def test_the_slider_script_is_a_file_not_inline_so_the_pricing_section_reads_whole(env):
    page = _pricing(env)
    assert "/static/plan_slider.js" in page
    section = page.split('id="pz-plans"')[1].split("</section>")[0].split("<script>")[0]
    for text in ("Pay as you go", "2,500 Instant AI minutes", "6,500 Instant AI minutes"):
        assert text in section
