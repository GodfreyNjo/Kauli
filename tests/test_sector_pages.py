"""The five sector pages (NGOs, media and broadcast, call centers, courses, interviews) and the developers overview."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env  # noqa: E402,F401
from webapp import solution_sectors  # noqa: E402

STATIC = Path(__file__).parent.parent / "webapp" / "static"
PAGES = {"ngos": ("field", "sp-bar-try", "Reach every community in"),
         "media-broadcast": ("news", "art-vsrt", "Ready subtitles and dubs."),
         "call-centers": ("call", "art-calls", "Every call transcribed, searchable and"),
         "e-learning": ("course", "art-lesson", "Built for"),
         "interview-transcription": ("interview", "art-int", "Interview transcripts with")}
LABELS = {"field": "Field Work", "news": "News", "call": "Call Centers", "course": "Courses", "interview": "Interviews"}


def _page(env, slug):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    r = env.client.get(f"/solutions/{slug}")
    assert r.status_code == 200, slug
    return r.text


@pytest.mark.parametrize("slug", list(PAGES))
def test_each_sector_page_has_its_look_the_pipeline_and_only_its_own_demo(env, slug):
    scenario, art, headline = PAGES[slug]
    html = _page(env, slug)
    assert art in html and headline in html
    assert 'id="pipeline"' in html and "pp-chips" in html and "API and webhooks" in html
    assert 'id="sp-file"' in html and 'id="sp-go"' in html and html.count('id="sp-go"') == 1
    assert f"/static/demo/{scenario}-demo.mp4" in html and (STATIC / "demo" / f"{scenario}-demo.mp4").exists()
    assert (STATIC / "demo" / f"{scenario}-demo.jpg").exists()
    assert f"{LABELS[scenario]}</span>" in html
    for other, label in LABELS.items():
        if other != scenario:
            assert f"{label}</span>" not in html, (slug, label)
    order = [html.index(mark) for mark in ('id="pipeline"', 'id="why-you"', 'id="demo"')]
    assert order == sorted(order)                                   # pipeline, benefits, then the demo


def test_every_named_destination_is_one_kauli_really_sends_to():
    real = {"Google Drive", "Google Docs", "Google Sheets", "Notion", "Slack", "Microsoft Teams", "Discord",
            "API and webhooks"}                         # connectable today; Dropbox and OneDrive are "Coming soon"
    for look in solution_sectors.PAGES.values():
        assert set(look["pipeline"]["dest"]) <= real


def test_no_page_promises_compliance(env):
    for slug in PAGES:
        html = _page(env, slug).lower()
        assert "stay compliant" not in html and "guarantee" not in html, slug


def test_the_developers_page_has_the_overview_and_keeps_the_full_reference(env):
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    html = env.client.get("/developers").text
    for mark in ("Turn media into business results", "Quick start", "Retrieve orders", "Channel notifications",
                 "AI assistants (MCP)", "Ready to start?", 'id="reference"', 'id="orders-ref"', 'id="create-ref"'):
        assert mark in html, mark
    assert html.count("<h1") == 1
