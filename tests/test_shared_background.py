"""Every signed-in page (customer and staff) has the account home's background.

The home, order window and order pages no longer set their own.
"""
import re
from pathlib import Path

CSS = (Path(__file__).parent.parent / "webapp" / "static" / "style.css").read_text(encoding="utf-8")
WASH = "linear-gradient(180deg, #f2f7ff 0%, #eaf2ff 38%, #f6f9ff 100%) fixed"


def test_one_rule_gives_every_signed_in_page_the_home_background_in_light_and_dark():
    assert f'html:not([data-theme="dark"]) body.staff-ui {{ background: {WASH}; }}' in CSS
    dark = "linear-gradient(180deg, #0b1424 0%, #0d1830 100%) fixed"
    assert f'html[data-theme="dark"] body.staff-ui {{ background: {dark}; }}' in CSS
    assert "body.staff-ui::before" in CSS and 'html[data-theme="dark"] body.staff-ui::before' in CSS


def test_the_pages_that_set_their_own_copy_of_it_do_not_any_more():
    for old in ("body:has(.hm-page) {", "body:has(.wizard-card) {", "body:has(.order-workspace-grid)",
                ".hm-page::before", "body.client-ui { background: #f3f7fd; }"):
        assert old not in CSS, old
    assert len(re.findall(r"#f2f7ff 0%", CSS)) == 1                 # the colours live in one place
