"""Kauli's animated logo and sonic logo: the files are there and small, the sign-in page plays the logo,
readers of other scripts keep their own lockup, the closing line is what Kauli sells, the chime marks a ready order."""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
from test_order_flow import env  # noqa: E402,F401
from webapp import brand  # noqa: E402

BRAND = ROOT / "webapp" / "static" / "brand"
STINGS = ("kauli-logo-sting-16x9.mp4", "kauli-logo-sting-9x16.mp4", "kauli-logo-sting-1x1.mp4", "kauli-logo-poster.png")
PARTS = ("blue", "orange", "disc", "play", "wave-blue", "wave-orange", "letters", "triangle", "bars")


def test_the_logo_parts_and_the_sounds_are_there_and_light():
    sizes = [(BRAND / f"logo-{p}.webp").stat().st_size for p in PARTS]
    assert sum(sizes) < 60 * 1024                                               # the whole animated logo
    for f in ("kauli-sonic-logo.mp3", "kauli-chime.mp3"):
        assert 5 * 1024 < (BRAND / f).stat().st_size < 120 * 1024, f
    for f in STINGS:
        assert (BRAND / f).stat().st_size < 1024 * 1024, f


def test_the_closing_line_is_what_kauli_sells_today():
    import make_brand_sting as sting
    assert sting.SERVICES == ["Transcription", "Translation", "Dubbing", "Subtitles"]
    assert "76+ languages" in sting.REACH and "Swahili" not in sting.REACH
    assert sting.T_CALL[0] < sting.T_ANSWER[0] < sting.T_BARS[0] < 1.5 < sting.LENGTH  # the picture follows the sound


def _motion_page():
    from jinja2 import Environment, FileSystemLoader
    env = Environment(loader=FileSystemLoader(str(ROOT / "webapp" / "templates")))
    return env.from_string('<head></head>{% set lm_class = "auth-brand-logo" %}{% set lm_height = 42 %}'
                           '{% include "_logo_motion.html" %}').render()


def test_the_animated_logo_has_every_part_and_one_name_for_screen_readers():
    page = _motion_page()
    for p in PARTS:
        assert f"/static/brand/logo-{p}.webp" in page
    assert page.count("lm-bar lm-bar-") == 5 and page.count("lm-wave lm-wave-") == 8 and "lm-play" in page
    assert page.count('aria-label="Kauli"') == 1 and page.count('alt=""') == 19        # one name; every part is silent
    assert "data-lm-sound" not in page                                           # no sound button unless asked for
    assert "_logo_motion.html" in (ROOT / "webapp/templates/login.html").read_text(encoding="utf-8")


def test_readers_of_other_scripts_keep_the_name_in_their_script():
    page = brand.localize_logos(_motion_page(), "ja")
    assert "logo-letters" not in page and "カウリ" in page and "auth-brand-logo" in page and "on-light" in page
    from jinja2 import Environment, FileSystemLoader
    env = Environment(loader=FileSystemLoader(str(ROOT / "webapp" / "templates")))
    dark = env.from_string('{% set lm_on_dark = true %}{% include "_logo_motion.html" %}').render()
    assert "lm--on-dark" in dark and "on-dark" in brand.localize_logos(dark, "ar")      # white name on the photo side
    assert brand.localize_logos(_motion_page(), "sw") == _motion_page()         # Latin script: the animated logo stays


def test_the_chime_plays_only_for_a_finished_order_and_can_be_turned_off():
    js = (ROOT / "webapp/static/order_follow.js").read_text(encoding="utf-8")
    assert 'READY = ["ready", "delivered", "completed"]' in js and "READY.indexOf(state.status) >= 0 && chime()" in js
    assert 'localStorage.getItem("kauli-sound") === "off"' in js and "/static/brand/kauli-chime.mp3" in js


def test_motion_respects_people_who_ask_for_less():
    css = (ROOT / "webapp/static/style.css").read_text(encoding="utf-8")
    assert ".lm .lm-art img, .lm .lm-disc { animation: none !important; opacity: 1 !important; }" in css
    js = (ROOT / "webapp/static/logo_motion.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in js


def test_staff_find_the_brand_kit_with_the_sound_button_and_every_download(env):
    user = {**dict(env.db.get_user("u1")), "role": "staff", "client_scope_id": "u1", "is_admin": 0}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: user)
    html = env.client.get("/staff/resources").text
    assert "Brand kit" in html and "data-lm-sound" in html and 'aria-label="Play the Kauli sound"' in html
    for f in STINGS + ("kauli-sonic-logo.mp3", "kauli-chime.mp3"):
        assert f"/static/brand/{f}" in html
        assert env.client.get(f"/static/brand/{f}").status_code == 200


def test_the_end_card_is_first_in_the_staff_video_library_in_every_shape(env):
    from webapp import media_library
    first = media_library.items()[0]
    assert first["slug"] == "brand-end-card" and first["group"] == "Brand" and "end of every video" in first["about"]
    assert [f["role"] for f in first["files"][:3]] == ["video", "video-vertical", "video-square"]
    assert first["main"]["path"].name == "kauli-logo-sting-16x9.mp4" and len(first["files"]) == 6
