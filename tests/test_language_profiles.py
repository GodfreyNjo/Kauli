"""Each language page says where its language is spoken (so it is not a copy of the others), and the regional
hubs link them."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli.providers.asr import TRANSKRIPTOR_LANGUAGES  # noqa: E402
from test_order_flow import env  # noqa: E402,F401
from webapp import language_profiles as lp  # noqa: E402
from webapp import seo_languages  # noqa: E402


@pytest.fixture
def visitor(env):
    """These pages are public: signed-in customers are sent to their account, so look at them as a visitor."""
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    return env


def _description(page):
    return re.search(r'<meta name="description" content="(.*?)"', page).group(1)


def test_every_language_has_a_profile_and_every_language_is_in_a_region():
    assert set(lp.PROFILES) == set(TRANSKRIPTOR_LANGUAGES)
    in_regions = {c for _n, _i, codes in lp.REGIONS.values() for c in codes}
    assert in_regions == set(lp.PROFILES)
    for code, fields in lp.PROFILES.items():
        assert len(fields) == 4 and all(x.strip() for x in fields), code
        assert not re.search(r"\d+%|\bmillion\b|\bbillion\b|most spoken|\bbest\b", " ".join(fields)), code


def test_two_language_pages_no_longer_read_the_same_once_the_name_is_swapped(visitor):
    def lines(slug):
        page = visitor.client.get(f"/transcribe/{slug}").text
        body = re.sub(r"<script.*?</script>|<style.*?</style>|<head.*?</head>|<nav.*?</nav>", " ", page, flags=re.S)
        return [ln.strip() for ln in re.sub(r"<[^>]+>", "\n", body).split("\n") if len(ln.strip()) > 25]
    a, b = lines("hebrew"), lines("sinhala")
    masked = {re.sub("Sinhala", "X", ln) for ln in b}
    same = sum(1 for ln in a if re.sub("Hebrew", "X", ln) in masked)
    assert same / len(a) < 0.92, (same, len(a))                  # it was 97% before each page had its own section


def test_a_language_page_has_its_own_section_questions_and_a_description_that_says_where(visitor):
    page = visitor.client.get("/transcribe/somali").text
    assert "Where Somali is spoken" in page and "northeastern Kenya" in page and "the Nordic countries" in page
    assert "Where is Somali spoken, and which kinds of Somali can I upload?" in page
    assert "Can I transcribe Somali recordings from outside Somalia?" in page
    assert "Spoken in Somalia" in _description(page)


def test_every_language_page_description_fits_a_search_result(visitor):
    for code, (label, *_rest) in TRANSKRIPTOR_LANGUAGES.items():
        page = visitor.client.get(f"/transcribe/{seo_languages.slugify(label)}").text
        assert 50 <= len(_description(page)) <= 160, (code, len(_description(page)))


def test_the_regional_hubs_list_their_languages_link_them_and_carry_structured_data(visitor):
    index = visitor.client.get("/regions").text
    assert "Transcription for every part of the world" in index and index.count('href="/regions/') >= len(lp.REGIONS)
    hub = visitor.client.get("/regions/south-asia").text
    for name in ("Bengali", "Tamil", "Urdu", "Marathi"):
        assert name in hub, name
    assert 'href="/transcribe/tamil"' in hub and "Spoken in the Indian state of Tamil Nadu" in hub
    assert '"@type": "CollectionPage"' in hub and '"@type": "FAQPage"' in hub and '"@type": "BreadcrumbList"' in hub
    assert "Do I have to be in South Asia to use Kauli?" in hub
    africa = visitor.client.get("/regions/africa").text
    assert "Swahili" in africa and "Kikuyu" in africa and 'href="/transcribe/amharic"' in africa
    assert visitor.client.get("/regions/atlantis").status_code == 404


def test_the_hubs_are_in_the_sitemap_and_linked_from_the_languages_page(visitor):
    sitemap = visitor.client.get("/sitemap.xml").text
    assert "/regions</loc>" in sitemap and "/regions/europe</loc>" in sitemap
    assert 'href="/regions/east-asia"' in visitor.client.get("/languages").text


def test_the_descriptions_are_cut_at_a_word():
    assert lp.fit("word " * 60).endswith("word.") and len(lp.fit("word " * 60)) <= 158
    assert lp.fit("short text") == "short text"
