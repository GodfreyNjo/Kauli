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


def test_the_home_page_says_from_the_lowest_plan_rate(env):
    from webapp import billing
    page = _home(env)
    rates = [billing.PLANS[p]["price_usd"] / billing.PLANS[p]["included_ai_minutes"] for p in ("pro", "premium")]
    shown = float(re.search(r"<b>From \$(0\.\d+)</b>", page).group(1))
    assert shown >= min(rates)                                     # never below the truth
    assert shown - min(rates) < 0.001                              # rounded up to the next thousandth only
    assert f"from ${shown:.3f} a minute on a plan" in page         # the search-result description says the same


def test_each_plan_card_shows_what_its_minutes_work_out_to(env):
    page = _home(env)
    assert "About $0.008 per Instant AI minute" in page
    assert page.count("per Instant AI minute") == 2                # Pro and Premium; Enterprise is a custom rate


def test_the_hero_has_no_small_print_line_under_its_buttons(env):
    assert "tk-hero-note" not in _home(env)
