"""Words timed to where the speech really is, and [bracketed tags] kept whole in the one-word look."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli import caption_formats as cf  # noqa: E402
from kauli import word_sync  # noqa: E402
from kauli.subtitles import timed_cues  # noqa: E402


def _seg(text, start=0, end=4000, voiced=None):
    return SimpleNamespace(final_text=text, written_text=text,
                           source_final_text=text, start_ms=start, end_ms=end, speaker_id=None,
                           segment_type="speech", words=[], voiced=voiced)


def test_words_share_only_the_stretches_where_someone_speaks_and_skip_the_pauses():
    voiced = [[1000, 2000], [3000, 4000]]                          # speech 1-2 s, a pause, speech 3-4 s
    got = word_sync.refine(0, 5000, [4, 4, 4, 4], voiced)
    assert got[0][0] == 1000 and got[-1][1] == 4000                # no word starts in the silence before or after
    assert got[1][1] <= 2000 and got[2][0] >= 3000                 # the pause falls between words two and three
    assert all(a[1] <= b[0] + 1 for a, b in zip(got, got[1:], strict=False))


def test_it_gives_up_when_there_is_too_little_speech_to_trust():
    assert word_sync.refine(0, 4000, [3, 3], [[100, 200]]) is None
    assert word_sync.refine(0, 4000, [3, 3], []) is None
    assert word_sync.refine(0, 4000, [], [[0, 4000]]) is None


def test_a_caption_without_word_times_is_timed_to_the_speech_when_it_is_known():
    spread = list(timed_cues(SimpleNamespace(segments=[_seg("one two three four")]), False))[0]
    heard = list(timed_cues(SimpleNamespace(segments=[_seg("one two three four", voiced=[[1500, 3500]])]), False))[0]
    assert spread[3][0][0] < 100                                   # spread over the whole caption: starts at once
    assert heard[3][0][0] == 1500 and heard[3][-1][1] <= 3500      # follows the speech instead


def _tone(path, plan):
    parts = [f"anullsrc=r=16000:cl=mono:d={d}" if kind == "quiet" else f"sine=frequency=300:sample_rate=16000:d={d}"
             for kind, d in plan]
    graph = "".join(f"[{i}:a]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1"
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for p in parts:
        cmd += ["-f", "lavfi", "-i", p]
    subprocess.run(cmd + ["-filter_complex", graph, str(path)], check=True)


def test_speech_is_found_in_a_recording_by_how_loud_it_is_and_kept_beside_it(tmp_path):
    wav = tmp_path / "talk.wav"
    _tone(wav, [("quiet", 1), ("tone", 1), ("quiet", 1), ("tone", 1)])
    cache = tmp_path / "voiced.json"
    got = word_sync.voiced_intervals(wav, cache)
    assert len(got) == 2 and cache.exists()
    assert abs(got[0][0] - 1000) <= 60 and abs(got[0][1] - 2000) <= 60
    assert abs(got[1][0] - 3000) <= 60 and abs(got[1][1] - 4000) <= 60
    assert word_sync.voiced_intervals(wav, cache) == got           # the second look reads the kept answer


def _words_shown(*segments):
    lines = cf.to_ass(SimpleNamespace(segments=list(segments)), "oneword").split("\n")
    return [ln.rsplit("}", 1)[1] for ln in lines if ln.startswith("Dialogue:")]


def test_a_square_bracket_tag_is_one_caption_and_never_split_in_the_one_word_look():
    shown = _words_shown(_seg("Thanks [SPEAKING IN TONGUES] and [APPLAUSE]. Bye", 0, 6000))
    assert shown == ["THANKS", "[SPEAKING IN TONGUES]", "AND", "[APPLAUSE]", "BYE"]
    assert _words_shown(_seg("[LAUGHTER]", 0, 2000)) == ["[LAUGHTER]"]


def test_a_bracket_that_never_closes_is_just_a_word_and_leading_dashes_are_dropped():
    assert _words_shown(_seg("--they [are known", 0, 3000)) == ["THEY", "[ARE", "KNOWN"]


def test_a_tag_keeps_the_time_of_its_first_word_even_with_real_word_times():
    times = ((1000, 1200), (1200, 1500), (1500, 1900), (1900, 2400))
    seg = _seg("Go [BIG CHEER] now", 1000, 3000)
    seg.words = [SimpleNamespace(start_ms=a, end_ms=b) for a, b in times]
    assert _words_shown(seg) == ["GO", "[BIG CHEER]", "NOW"]


def _secs(clock):
    hours, minutes, seconds = clock.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _spans(*segments):
    lines = cf.to_ass(SimpleNamespace(segments=list(segments)), "oneword").split("\n")
    fields = [(ln.split(","), ln.rsplit("}", 1)[1]) for ln in lines if ln.startswith("Dialogue:")]
    return [(_secs(f[1]), _secs(f[2]), word) for f, word in fields]


def test_words_said_in_a_rush_are_shown_one_after_another_never_on_top_of_each_other():
    rush = _seg("I have kept quiet about this", 1000, 1100)             # six words inside a tenth of a second
    spans = _spans(rush)
    assert [w for _a, _b, w in spans] == ["I", "HAVE", "KEPT", "QUIET", "ABOUT", "THIS"]
    for (a1, b1, _), (a2, _b2, _) in zip(spans, spans[1:], strict=False):
        assert b1 <= a2 + 0.001 and b1 - a1 >= 0.139                   # one at a time, each on screen long enough


def test_a_caption_never_starts_before_the_word_before_it_and_words_never_overlap_across_captions():
    early_tag = _seg("Thanks [APPLAUSE] now", 0, 4000, voiced=[[1000, 2000], [3000, 4000]])
    spans = _spans(early_tag)
    starts = [a for a, _b, _w in spans]
    assert starts == sorted(starts)                                    # in the order they are written
    for (_a1, b1, _), (a2, _b2, _) in zip(spans, spans[1:], strict=False):
        assert b1 <= a2 + 0.001
