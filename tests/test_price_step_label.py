"""An Instant AI order the free minutes can cover has no price to work out: the step says it checks the free minutes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from webapp import js_strings  # noqa: E402

STATIC = Path(__file__).parent.parent / "webapp" / "static"
WIZARD = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
FOLLOW = (STATIC / "order_follow.js").read_text(encoding="utf-8")


def test_the_step_checks_free_minutes_only_for_an_instant_ai_order_with_minutes_left():
    assert 'kT("Checking your free minutes")' in WIZARD
    assert 'tier.value === "ai"' in WIZARD                                   # a human-reviewed order is priced
    assert "dataset.freeMinutes" in WIZARD                                   # and so is one with no free minutes left
    assert 'data.dataset.allowanceTranslate === "1"' in WIZARD              # translation is covered on paid plans only
    assert 'kT("Calculating cost")' in WIZARD                                # every other order works out its cost
    assert "Working out your price" not in WIZARD + FOLLOW


def test_an_order_a_paid_plan_covers_has_no_cost_step():
    assert 'data.dataset.planPaid === "1" && free) return null' in WIZARD
    assert "dataset.humanMinutes" in WIZARD                     # included human minutes count as covered too
    assert '.filter((t) => t !== null)' in WIZARD                           # the step is left out, not shown blank
    assert "stepSetter(stepAt(d.step))" in WIZARD               # the stages still land on the right step
    assert "return t !== null" in FOLLOW


def test_the_window_that_follows_the_order_says_the_same():
    assert "window.kauliPriceStepLabel = priceStepLabel" in WIZARD
    assert "window.kauliPriceStepLabel()" in FOLLOW
    assert 'kT("Checking your audio"), priceStep' in FOLLOW
    assert 'kT("Calculating cost")' in FOLLOW


def test_the_new_words_are_translated_with_the_other_step_words():
    assert "Checking your free minutes" in js_strings.english_strings()
