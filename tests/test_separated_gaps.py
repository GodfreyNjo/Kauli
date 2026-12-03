"""With the background separated, silent stretches no longer play the original recording (and its speech) again."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent))
from kauli.models import Segment  # noqa: E402
from webapp import kedapp_render  # noqa: E402


def _gap(i, text):
    return Segment(segment_id=f"g{i}", index=i, start_ms=i * 1000, end_ms=i * 1000 + 900, segment_type="gap",
                   audio_path=f"{i}.wav", edited_text=text or None)


def test_only_the_sounds_people_make_still_come_from_the_original(tmp_path):
    order = {"outdir": str(tmp_path), "target_lang": "en"}
    texts = ("", "[MUSIC PLAYING]", "[LAUGHS]", "[APPLAUSE]")
    job = SimpleNamespace(segments=[_gap(i, text) for i, text in enumerate(texts)])
    assert len(kedapp_render.placements(order, job, 8000)) == 4                   # not separated: as before
    (tmp_path / "kedapp_background.wav").write_bytes(b"x")
    assert [p.path for p in kedapp_render.placements(order, job, 8000)] == ["2.wav", "3.wav"]
