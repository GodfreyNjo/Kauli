"""Draft audio of a delivered dub is removed 48 hours after delivery, unless the customer has asked for changes."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import _staff, dub  # noqa: E402,F401
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import draft_audio  # noqa: E402

from kauli.models import Job  # noqa: E402


def _deliver(env, order, hours_ago):
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'delivered', status_changed_at = ? WHERE id = ?",
                 (time.time() - hours_ago * 3600, order["id"]))
    conn.commit()
    conn.close()


def _drafts(order):
    """Draft files beside the audio the saved job really uses."""
    out = Path(order["outdir"])
    kept = {s.audio_path for s in Job.load(str(out / "manifest.json")).segments if s.audio_path}
    old = out / "segments" / "s0_old_version.wav"
    old.write_bytes(b"old take")
    for name in ("kedapp_voices.wav", "kedapp_bed.wav", "kedapp_vocals.wav", "kedapp_background.wav",
                 "kedapp_peaks_bed_20_1.json"):
        (out / name).write_bytes(b"x" * 100)
    (out / "kedapp_history").mkdir(exist_ok=True)
    (out / "kedapp_history" / "step1.json").write_text("{}", encoding="utf-8")
    job = Job.load(str(out / "manifest.json"))
    job.provider_audio = {"azure": {"lines": {"s0": {"audio_path": str(old)}}, "voices": {"names": {}, "files": {}}}}
    job.save(str(out / "manifest.json"))
    return out, kept, old


def test_forty_eight_hours_after_delivery_the_drafts_go_and_what_was_delivered_stays(env, dub):
    out, kept, old = _drafts(dub)
    (out / "dub_es.wav").write_bytes(b"the delivered dub")
    _deliver(env, dub, hours_ago=49)
    assert draft_audio.sweep_once() == 1
    assert not old.exists() and not (out / "kedapp_voices.wav").exists() and not (out / "kedapp_vocals.wav").exists()
    assert not (out / "kedapp_history").exists() and not list(out.glob("kedapp_peaks_*"))
    assert all(Path(p).exists() for p in kept)                      # the saved job keeps its audio
    assert (out / "dub_es.wav").read_bytes() == b"the delivered dub"           # the delivered dub is never touched
    assert Job.load(str(out / "manifest.json")).provider_audio == {}
    assert (out / draft_audio.MARKER).exists() and draft_audio.sweep_once() == 0   # done once


def test_nothing_is_removed_before_48_hours_or_after_the_customer_has_asked_for_changes(env, dub):
    out, kept, old = _drafts(dub)
    _deliver(env, dub, hours_ago=10)
    assert draft_audio.sweep_once() == 0 and old.exists()                       # too soon
    _deliver(env, dub, hours_ago=60)
    env.db.create_message(dub["id"], dub["client_id"], "client", "I would like a revision on the second line.")
    assert draft_audio.sweep_once() == 0 and old.exists()                       # the customer wrote after delivery
    assert not (out / draft_audio.MARKER).exists()


def test_an_order_that_was_reopened_for_a_revision_is_left_alone(env, dub):
    out, kept, old = _drafts(dub)
    _deliver(env, dub, hours_ago=100)
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'awaiting_review' WHERE id = ?", (dub["id"],))
    conn.commit()
    conn.close()
    assert draft_audio.sweep_once() == 0 and old.exists()


def test_an_order_with_no_manifest_is_marked_done_once_and_not_announced_again(env, dub):
    out = Path(dub["outdir"])
    (out / "manifest.json").unlink()
    (out / "kedapp_voices.wav").write_bytes(b"x" * 10)
    _deliver(env, dub, hours_ago=60)
    assert draft_audio.sweep_once() == 1 and not (out / "kedapp_voices.wav").exists()
    assert (out / draft_audio.MARKER).exists() and draft_audio.sweep_once() == 0     # not listed again every hour


def test_an_order_delivered_again_after_a_revision_is_cleaned_again(env, dub):
    import os
    out, kept, old = _drafts(dub)
    _deliver(env, dub, hours_ago=60)
    assert draft_audio.sweep_once() == 1
    marker = out / draft_audio.MARKER
    long_ago = time.time() - 200 * 3600                                                  # the first clean-up
    os.utime(marker, (long_ago, long_ago))
    old.write_bytes(b"a later take")
    _deliver(env, dub, hours_ago=50)                                                   # delivered again since then
    assert draft_audio.sweep_once() == 1 and not old.exists()
