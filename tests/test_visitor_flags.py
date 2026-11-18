"""The flags under the home page headline follow the visitor's country, and only show languages Kauli supports."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import visitor_flags  # noqa: E402

NAMES = {c: c for c in ("en", "sw", "ki", "fr", "es", "ar", "pt", "de", "zh", "yue", "ja", "ko", "ms", "ta", "id", "vi",
                        "th", "tl", "hi", "ur", "bn", "tr", "ru", "it", "nl", "pl", "uk")}


def _codes(country, names=NAMES):
    return [f["code"] for f in visitor_flags.for_country(country, names)]


def test_singapore_sees_english_chinese_malay_and_tamil_first():
    assert _codes("SG")[:4] == ["en", "zh", "ms", "ta"]
    assert _codes("sg") == _codes("SG")                                   # any letter case


def test_china_sees_chinese_first_with_its_own_flag():
    flags = visitor_flags.for_country("CN", NAMES)
    assert flags[0]["code"] == "zh" and flags[0]["flag"] == "flag-cn"


def test_nobody_gets_the_same_flag_twice_in_their_own_region():
    for country in visitor_flags.REGIONS:
        shown = [f["flag"] for f in visitor_flags.for_country(country, NAMES) if f["flag"]]
        assert len(shown) == len(set(shown)), country


def test_an_unknown_country_or_none_gets_the_usual_set_unchanged():
    usual = ["en", "sw", "ki", "fr", "es", "ar", "pt", "de"]
    assert _codes(None) == usual and _codes("ZZ") == usual and _codes("") == usual and _codes("US") == usual


def test_only_supported_languages_are_ever_shown():
    assert "ta" not in _codes("SG", {k: v for k, v in NAMES.items() if k != "ta"})


def test_chinese_in_taiwan_is_a_badge_with_the_character_not_a_flag():
    first = visitor_flags.for_country("TW", NAMES)[0]
    assert first["code"] == "zh" and first["flag"] == "" and first["glyph"] == "中"


def test_every_flag_a_region_can_show_has_a_style_and_an_image():
    css = (Path(__file__).parent.parent / "webapp" / "static" / "style.css").read_text(encoding="utf-8")
    for flag in set(visitor_flags.FLAG.values()):
        assert f".{flag} " in css or f".{flag}{{" in css, flag
        if flag in ("flag-en", "flag-ke", "flag-fr", "flag-es", "flag-sa", "flag-pt", "flag-de"):
            continue                                                       # drawn in CSS
        assert (Path(__file__).parent.parent / "webapp" / "static" / "flags" / (flag[5:] + ".svg")).exists(), flag


@pytest.fixture
def visitor(env, monkeypatch):
    monkeypatch.setattr(env.app, "current_user", lambda request: None)
    return env


def _row(html):
    section = re.search(r'<section class="tk-langs lx".*?</section>', html, re.S).group(0)
    return re.findall(r'<span class="(?:lang-flag|lang-dot)[^"]*" title="([^"]+)"', section)


def test_the_home_page_shows_the_flags_of_the_visitors_country(visitor):
    singapore = visitor.client.get("/", headers={"cf-ipcountry": "SG"}).text
    assert _row(singapore)[:4] == ["English", "Chinese (Mandarin)", "Malay", "Tamil"]
    assert 'class="lang-flag flag-my"' in singapore
    kenya = _row(visitor.client.get("/", headers={"cf-ipcountry": "KE"}).text)
    assert kenya[:2] == ["Swahili", "English"]
    usual = _row(visitor.client.get("/").text)
    assert usual[:3] == ["English", "Swahili", "Kikuyu (Gikuyu)"]
    assert "in 76+ languages" in visitor.client.get("/").text            # never the exact count


def test_a_country_can_be_looked_at_with_flags_in_the_address(visitor):
    assert _row(visitor.client.get("/?flags=JP").text)[0] == "Japanese"
    assert _row(visitor.client.get("/?flags=NOTACODE").text)[:2] == ["English", "Swahili"]   # not a country: ignored
