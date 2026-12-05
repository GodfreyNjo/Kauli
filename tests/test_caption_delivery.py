"""Captions delivered the way the leading caption services deliver them: each caption on screen from its first spoken
word to its last (from the recogniser's word times), and the layout the customer asks for - one or two lines,
standard (42) or short (32) characters a line - in SRT and VTT downloads."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli import subtitles  # noqa: E402
from kauli.models import Job, Segment, Word  # noqa: E402
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from test_media_preview import _finished  # noqa: E402

TEXT = ("Thanks everyone for joining today because our launch moves to the fifteenth of March, so marketing needs the "
        "final assets by next Friday.")


def _timed_job(text=TEXT, start=2000, gap=0):
    """One segment whose words are each 300 ms long, with a pause of `gap` ms after the tenth word."""
    words, t = [], start
    for i, w in enumerate(text.split()):
        words.append(Word(w, t, t + 300))
        t += 300 + (gap if i == 9 else 0)
    job = Job(source_path="x.wav", source_language="en", target_language="en", providers={})
    job.segments = [Segment(segment_id="s0", index=0, start_ms=0, end_ms=t + 3000, source_transcript=text, spoken=text,
                            words=words)]
    return job, words


def test_each_caption_starts_on_its_first_word_not_on_a_share_of_the_segment():
    job, words = _timed_job()
    cues = subtitles.timed_cues(job)
    assert cues[0][0] == words[0].start_ms == 2000                                     # not at the segment's start (0)
    said = 0
    for start, _end, text, _w in cues:
        assert start == words[said].start_ms                                           # on the word itself
        said += len(text.split())
    assert said == len(words)


def test_a_caption_leaves_the_screen_in_the_pause_not_over_the_next_words():
    job, words = _timed_job(gap=4000)
    cues = subtitles.timed_cues(job)
    for (s, e, _t, _w), nxt in zip(cues, cues[1:], strict=False):
        assert e <= nxt[0] - subtitles.CUE_GAP_MS or e == s + 1                         # never over the next caption
    first_after_pause = next(c for c in cues if c[0] == words[10].start_ms)
    before = cues[cues.index(first_after_pause) - 1]
    assert before[1] < words[10].start_ms                                               # gone before the speech resumes


def test_one_line_captions_and_short_lines_on_request():
    job, _ = _timed_job()
    for shape, width in (((1, 42), 42), ((1, 32), 32), ((2, 32), 32)):
        cues = subtitles.build_cues(job, shape=shape)
        assert " ".join(c[2].replace("\n", " ") for c in cues) == TEXT                  # no word lost
        for _s, _e, text in cues:
            lines = text.split("\n")
            assert len(lines) <= shape[0] and all(len(line) <= width for line in lines), text
    assert len(subtitles.build_cues(job, shape=(1, 42))) > len(subtitles.build_cues(job))


def test_the_layout_choice_falls_back_to_two_standard_lines():
    assert subtitles.layout() == (2, 42)
    assert subtitles.layout("1", "32") == (1, 32)
    assert subtitles.layout("7", "abc") == (2, 42)
    assert subtitles.to_srt(_timed_job()[0]) == subtitles.to_srt(_timed_job()[0], shape=subtitles.layout(None, None))


def test_srt_and_vtt_downloads_follow_the_layout(env, wav_bytes):
    order = _finished(env, wav_bytes)

    def get(**p):
        return env.client.get(f"/account/orders/{order['id']}/export?" + "&".join(f"{k}={v}" for k, v in p.items()))
    vtt = get(format="vtt", lines=1, chars=32)
    assert vtt.status_code == 200 and vtt.headers["content-type"].startswith("text/vtt")
    assert vtt.text.startswith("WEBVTT") and " --> " in vtt.text
    assert "_transcript.vtt" in vtt.headers["content-disposition"]
    srt = get(format="srt", lines=1, chars=32)
    assert srt.status_code == 200
    blocks = [b.split("\n")[2:] for b in srt.text.strip().split("\n\n")]
    assert blocks and all(len(b) == 1 and len(b[0]) <= 32 for b in blocks)
    assert get(format="srt", lines="x", chars="x").status_code == 200                   # a bad choice falls back


def test_the_download_panel_offers_vtt_and_the_caption_layout():
    root = Path(__file__).parent.parent / "webapp"
    html = (root / "templates" / "_transcript_tools.html").read_text(encoding="utf-8")
    js = (root / "static" / "transcript_tools.js").read_text(encoding="utf-8")
    assert 'value="vtt"' in html and 'id="tx-cap-set"' in html
    assert 'name="tx-lines" value="1"' in html and 'name="tx-chars" value="32"' in html
    assert '"lines=" +' in js and '"chars=" +' in js and 'pick("tx-lines"' in js


def test_the_download_script_parses():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed here")
    script = Path(__file__).parent.parent / "webapp" / "static" / "transcript_tools.js"
    assert subprocess.run([node, "--check", str(script)], capture_output=True).returncode == 0
