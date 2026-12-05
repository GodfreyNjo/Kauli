"""Captions for social media: one word at a time in a colour the customer chooses, sizes for the places a video is
posted, and sharing the finished video."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli import caption_formats as cf  # noqa: E402
from test_captioned_video import _ready_order  # noqa: E402
from test_order_flow import env, wav_bytes  # noqa: E402,F401

STATIC = Path(__file__).parent.parent / "webapp" / "static"


def _job(text="Hello there, my friend. Thanks!", words=None):
    spoken = [SimpleNamespace(start_ms=a, end_ms=b) for a, b in (words or [])]
    seg = SimpleNamespace(final_text=text, written_text=text,
                          source_final_text=text, start_ms=1000, end_ms=5000, speaker_id=None,
                          segment_type="speech", words=spoken)
    return SimpleNamespace(segments=[seg])


def _events(ass):
    return [ln for ln in ass.split("\n") if ln.startswith("Dialogue:")]


def test_a_look_with_a_size_and_a_colour_has_one_name_that_reads_back():
    assert cf.variant("oneword") == "oneword" and cf.variant("social", "original", "ffe500") == "social"
    name = cf.variant("oneword", "vertical", "ff2d95")
    assert name == "oneword-vertical-FF2D95" and cf.parse_variant(name) == ("oneword", "vertical", "FF2D95")
    assert cf.parse_variant("social") == ("social", "original", "FFE500")
    for good in ("default", "oneword-square-39FF14", "social-landscape-00B2FF"):
        assert good in cf.Looks(cf.STYLES)
    bad_names = ("neon", "oneword-wide-FF2D95", "oneword-vertical-ZZZZZZ", "oneword-vertical-ff2d95", "../etc",
                 "a-b-c-d", "")
    for bad in bad_names:
        assert bad not in cf.Looks(cf.STYLES), bad


def test_one_word_shows_a_single_uppercase_word_in_the_chosen_colour_and_never_two_at_once():
    ass = cf.to_ass(_job(), "oneword", width=1080, height=1920, color="FF2D95")
    events = _events(ass)
    texts = [ev.rsplit("}", 1)[1] for ev in events]
    assert texts == ["HELLO", "THERE", "MY", "FRIEND", "THANKS"]                  # no punctuation, one word each
    assert all("\\1c&H952DFF&" in ev for ev in events)  # FF2D95, blue first as ASS wants
    spans = [(ev.split(",")[1], ev.split(",")[2]) for ev in events]
    for (_, end), (start, _) in zip(spans, spans[1:], strict=False):
        assert end <= start                                                      # a word is gone before the next shows
    assert "Alignment" in ass and "Style: Default" in ass


def test_one_word_follows_the_real_word_times_and_never_stays_about_a_second_longer():
    words = [[1000, 1300], [1300, 1700], [4000, 4400]]
    events = _events(cf.to_ass(_job("Hello there friend", words), "oneword"))
    starts = [ev.split(",")[1] for ev in events]
    assert starts == ["0:00:01.00", "0:00:01.30", "0:00:04.00"]
    assert events[1].split(",")[2] == "0:00:02.00"  # "there" leaves with its caption, before the 2.3 s pause ends


def test_the_social_look_lights_the_spoken_word_in_the_chosen_colour_and_yellow_by_default():
    assert "\\1c&H952DFF&" in cf.to_ass(_job(), "social", color="FF2D95")
    assert "\\1c&H00E5FF&" in cf.to_ass(_job(), "social")


def _margin(w, h):
    lines = cf.to_ass(_job(), "oneword", width=w, height=h).split("\n")
    row = [ln for ln in lines if ln.startswith("Style: Default")][0]
    return int(row.split(",")[-2])


def test_one_word_sits_high_in_a_tall_frame_and_low_in_a_wide_one():
    assert _margin(1080, 1920) == round(1920 * 0.28) and _margin(1080, 1080) == round(1080 * 0.28)
    assert _margin(1920, 1080) == round(1080 * 0.14)


def test_the_picker_offers_one_word_and_the_social_sizes_and_colours():
    assert [k for k, _, _ in cf.picker()][-2:] == ["social", "oneword"]
    assert set(cf.FORMATS) == {"original", "vertical", "square", "portrait", "landscape"}
    assert cf.FORMATS["vertical"][1] == (1080, 1920) and cf.FORMATS["portrait"][1] == (1080, 1350)
    assert cf.COLORS["yellow"] == cf.DEFAULT_COLOR and all(len(h) == 6 for h in cf.COLORS.values())
    assert cf.output_size("original", 465, 833) == (464, 832) and cf.output_size("square", 10, 10) == (1080, 1080)


def _clip(tmp_path, w=640, h=360):
    out = tmp_path / "clip.mp4"
    source = f"testsrc=size={w}x{h}:rate=25:duration=2"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", source, "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", str(out)], check=True)
    return out


def _size(path):
    got = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout.strip()
    return tuple(int(x) for x in got.split(","))


SIZES = (("vertical", (1080, 1920)), ("square", (1080, 1080)), ("portrait", (1080, 1350)), ("original", (640, 360)))


def test_a_wide_video_is_remade_for_each_social_size_with_the_captions_burned_in(tmp_path):
    clip = _clip(tmp_path)
    for fmt, size in SIZES:
        ass = tmp_path / f"{fmt}.ass"
        ass.write_text(cf.to_ass(_job(), "oneword", width=size[0], height=size[1], color="39FF14"), encoding="utf-8")
        out = tmp_path / f"{fmt}.mp4"
        framed = None if fmt == "original" else size
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip), "-vf", cf.video_filter(str(ass), framed),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)], check=True)
        assert _size(out) == size, fmt


def test_the_video_is_made_from_the_variant_asked_for_and_only_a_known_one(env, wav_bytes, monkeypatch):
    started = []
    monkeypatch.setattr(env.app, "_render_captioned_video", lambda o, s: started.append(s))
    order = _ready_order(env, wav_bytes)
    url = f"/account/orders/{order['id']}/captioned-video"
    ask = {"headers": {"accept": "application/json"}}
    ok = env.client.post(url, data={"style": "oneword-vertical-FF2D95"}, **ask)
    assert ok.json()["outcome"] == "started" and started == ["oneword-vertical-FF2D95"]
    again = env.client.post(url, data={"style": "oneword-vertical-FF2D95"}, **ask)
    assert again.json()["outcome"] == "rendering"                                # the same choice is not made twice
    other = env.client.post(url, data={"style": "oneword-square-FF2D95"}, **ask)
    assert other.json()["outcome"] == "started" and len(started) == 2            # a different size is its own video
    for bad in ("oneword-vertical-nothex", "oneword-wide-FF2D95", "oneword-vertical-ff2d95"):
        assert env.client.post(url, data={"style": bad}, **ask).json()["outcome"] == "error", bad
    status = env.client.get(f"{url}/status?style=oneword-vertical-FF2D95").json()
    assert status["state"] == "rendering"


def test_each_size_and_colour_is_its_own_file_and_downloads_when_it_exists(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    name = "oneword-vertical-FF2D95"
    assert env.client.get(f"/account/orders/{order['id']}/download/captioned_{name}").status_code == 404
    path = Path(order["outdir"]) / f"captioned_{name}_{order['target_lang']}.mp4"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"video")
    got = env.client.get(f"/account/orders/{order['id']}/download/captioned_{name}")
    assert got.status_code == 200 and got.content == b"video"
    wide = env.client.get(f"/account/orders/{order['id']}/download/captioned_oneword-wide-FF2D95")
    assert wide.status_code == 404


def test_the_page_has_the_colour_swatches_the_size_choice_and_the_share_buttons(env, wav_bytes):
    order = _ready_order(env, wav_bytes)
    page = env.client.get(f"/account/orders/{order['id']}").text
    panel = page.split('id="cc-style-box"')[1].split("</div>\n        <button")[0]
    assert 'value="oneword"' in panel and "Highlight colour" in panel and 'id="cc-color-custom"' in panel
    assert panel.count('class="cc-swatch"') == len(cf.COLORS) and 'data-color="FF2D95"' in panel
    for key, (label, _size) in cf.FORMATS.items():
        assert f'<option value="{key}">{label}</option>' in panel
    dialog = page.split('id="tx-download-dialog"')[1].split("</dialog>")[0]
    assert 'id="tx-share-row"' in dialog and 'id="tx-share-native"' in dialog
    for site in ("YouTube", "TikTok", "Instagram", "Facebook", "X", "LinkedIn"):
        assert f'data-site="{site}"' in dialog, site
    assert "cc-oneword" in (STATIC / "style.css").read_text(encoding="utf-8")


def test_the_script_asks_for_the_chosen_variant_shows_one_word_and_offers_sharing():
    js = (STATIC / "caption_styles.js").read_text(encoding="utf-8")
    assert "window.kauliOneWord" in js and "function variant()" in js and "navigator.share" in js and "canShare" in js
    assert 'body: "style=" + encodeURIComponent(style)' in js and "var style = variant();" in js
    template = Path(__file__).parent.parent / "webapp" / "templates" / "order_detail.html"
    page = template.read_text(encoding="utf-8")
    assert 'classList.contains("cc-oneword")' in page and "window.kauliOneWord" in page
