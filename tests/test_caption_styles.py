"""The caption looks (Default, Minimal, Highlight, Underlined, Shadow), the picker under the player, and the captioned
video that is made in the chosen look from the download window."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli import caption_formats as cf  # noqa: E402
from test_captioned_video import _job, _ready_order  # noqa: E402
from test_order_flow import env, wav_bytes  # noqa: E402,F401

STATIC = Path(__file__).parent.parent / "webapp" / "static"


def _style_line(look):
    lines = cf.to_ass(_job(), look).split("\n")
    return [ln for ln in lines if ln.startswith("Style: Default")][0].split(",")


def test_the_picker_lists_the_five_looks_and_the_word_by_word_one_with_what_each_is_for():
    picker = cf.picker()
    assert [k for k, _, _ in picker] == ["default", "minimal", "highlight", "underline", "shadow", "social"]
    names = {k: n for k, n, _ in picker}
    assert names["underline"] == "Underlined" and names["social"] == "Social"
    assert {k: d for k, _, d in picker}["highlight"] == "Yellow background, black text."
    assert "classic" in cf.STYLES and "box" in cf.STYLES                    # old links keep working


def test_each_look_is_burned_in_the_way_it_is_described():
    default, highlight = _style_line("default"), _style_line("highlight")
    assert default[3] == "&H00FFFFFF" and default[15] == "3" and default[5] == "&H40000000"      # white on a dark box
    assert highlight[3] == "&H00000000" and highlight[5] == "&H0000D6FF" and highlight[15] == "3"  # black on yellow
    assert _style_line("underline")[9] == "-1" and _style_line("default")[9] == "0"             # underlined only there
    shadow, minimal = _style_line("shadow"), _style_line("minimal")
    assert shadow[17] == "4" and shadow[15] == "1" and minimal[15] == "1" and minimal[17] == "0"  # a shadow, no box
    assert cf.to_ass(_job(), "nonsense") == cf.to_ass(_job(), "default")                       # unknown: the default


def _dialog(page):
    return page.split('id="tx-download-dialog"')[1].split("</dialog>")[0]


def test_the_page_offers_the_picker_and_the_video_download(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    page = env.client.get(f"/account/orders/{order['id']}").text
    select = page.split('id="cc-style"')[1].split("</select>")[0]
    assert "Caption Style" in page and select.count("<option") == 6 and 'value="highlight"' in select
    dialog = _dialog(page)
    assert 'name="tx-fmt" value="video"' in dialog and "Video with captions" in dialog
    for text in ("File Format", "Output Layout", "Additional Options", "Include timestamps", "Include speaker labels",
                 "Download Transcript", "Select a format and configure the output options.", "Cancel",
                 ".docx, best for editing"):
        assert text in dialog, text


def test_a_transcript_only_order_has_no_video_choice_in_the_download_window(env, wav_bytes):
    order = _ready_order(env, wav_bytes, video=False)
    dialog = _dialog(env.client.get(f"/account/orders/{order['id']}").text)
    assert 'value="video"' not in dialog and 'value="docx"' in dialog


def test_the_download_window_asks_for_the_video_as_json_and_is_told_what_happened(env, wav_bytes, monkeypatch):
    started = []
    monkeypatch.setattr(env.app, "_render_captioned_video", lambda o, s: started.append(s))
    order = _ready_order(env, wav_bytes)
    url = f"/account/orders/{order['id']}/captioned-video"
    ask = {"headers": {"accept": "application/json"}, "data": {"style": "highlight"}}
    first = env.client.post(url, **ask)
    assert first.status_code == 200 and first.json()["outcome"] == "started"
    again = env.client.post(url, **ask)
    assert again.json()["outcome"] == "rendering" and started == ["highlight"]             # one render, not two
    bad = env.client.post(url, headers=ask["headers"], data={"style": "neon"})
    assert bad.json()["outcome"] == "error"
    plain = _ready_order(env, wav_bytes, entitled=False)
    upgrade = env.client.post(f"/account/orders/{plain['id']}/captioned-video", **ask)
    assert upgrade.json()["outcome"] == "upgrade"


def test_the_script_restyles_the_captions_at_once_and_follows_the_video_to_the_end():
    js = (STATIC / "caption_styles.js").read_text(encoding="utf-8")
    assert '" cc-" + v' in js and "kauliCaptionStyle" in js                  # the captions over the player, remembered
    assert "captioned-video/status?style=" in js and "/download/captioned_" in js
    assert '"Accept": "application/json"' in js
    assert "}, true);" in js and "e.stopPropagation()" in js                 # it answers before the transcript download
    assert "window.kauliWords = function" in js and 'span.className = "cc-on"' in js    # the spoken word is lit
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".order-caption-overlay.cc-social .cc-on { color: #ffe500; }" in css
    for look in ("default", "minimal", "highlight", "underline", "shadow", "social"):
        assert f".order-caption-overlay.cc-{look}" in css, look
