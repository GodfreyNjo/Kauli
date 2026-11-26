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
    assert [k for k, _, _ in picker] == ["default", "minimal", "highlight", "underline", "shadow", "social", "oneword"]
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
    assert "Caption Style" in page and select.count("<option") == 7 and 'value="highlight"' in select
    dialog = _dialog(page)
    assert 'name="tx-fmt" value="video"' in dialog and "Video with captions" in dialog
    for text in ("Formats", "Split options", "Timestamps", "Speaker labels", "Transcription preview", "Clipboard",
                 'value="pdf"', 'value="docx"', 'value="txt"', 'value="srt"', 'value="csv"', 'value="clip"'):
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


def _spoken_job(words=True, text="Hello there my friend."):
    from types import SimpleNamespace
    spoken = [SimpleNamespace(text=w, start_ms=a, end_ms=b, confidence=1.0)
               for w, a, b in (("Hello", 1000, 1400), ("there", 1500, 1800), ("my", 2500, 2650),
                               ("friend.", 2700, 3200))]
    seg = SimpleNamespace(final_text=text, written_text=text,
                          source_final_text=text, start_ms=1000, end_ms=3200, speaker_id=None,
                          segment_type="speech", words=spoken if words else [])
    return SimpleNamespace(segments=[seg])


def test_each_word_is_lit_at_the_time_it_is_really_spoken():
    from kauli.subtitles import cue_dicts
    cue = cue_dicts(_spoken_job())[0]
    # their own times; a short pause keeps a word lit
    assert cue["w"] == [[1000, 1500], [1500, 2050], [2500, 2700], [2700, 3200]]
    ass = cf.to_ass(_spoken_job(), "social")
    # Hello: lit at 0 ms and off at 500 ms, relative to the caption; "my": lit 1.5 s in, not spread by length
    assert r"\t(0,1,\1c&H00E5FF&)\t(500,501,\1c&HFFFFFF&)" in ass
    assert r"\t(1500,1501,\1c&H00E5FF&)" in ass


def test_a_translated_or_corrected_word_takes_the_time_of_the_word_at_the_same_place():
    from kauli.subtitles import cue_dicts
    cue = cue_dicts(_spoken_job(text="Habari rafiki yangu"))[0]                     # three words over four spoken ones
    assert len(cue["w"]) == 3 and cue["w"][0][0] == 1000 and cue["w"][-1][1] >= 3000
    assert all(a[1] > a[0] for a in cue["w"]) and [w[0] for w in cue["w"]] == sorted(w[0] for w in cue["w"])


def test_without_word_times_the_words_are_spread_over_the_real_speech_not_the_display_time():
    from kauli.subtitles import cue_dicts
    cue = cue_dicts(_spoken_job(words=False, text="one two three four"))[0]
    # the 6-second display window is not what the words follow
    assert cue["w"][0][0] == 1000 and cue["w"][-1][1] <= 3200 + 250


def test_the_preview_and_the_editor_read_the_playhead_every_frame():
    js = (STATIC / "caption_styles.js").read_text(encoding="utf-8")
    assert "cue.w && cue.w.length === flat.length" in js
    editor = (STATIC / "editor.js").read_text(encoding="utf-8")
    assert "requestAnimationFrame(followPlayhead)" in editor and "const HOLD_MS" in editor
    page = (STATIC.parent / "templates" / "order_detail.html").read_text(encoding="utf-8")
    assert "requestAnimationFrame(follow)" in page
