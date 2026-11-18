"""Instant AI orders that end up parked in staff review ship by themselves; Human-reviewed and flagged ones do not."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401

from webapp import instant_ai_release as rel  # noqa: E402


def _park(env, wav_bytes, tmp_path, tier="ai", flagged=0, human_vo=0, age=600, manifest=True):
    order = env.order_from(env.place(wav_bytes, review_tier=tier))
    outdir = tmp_path / f"out-{order['id']}"
    outdir.mkdir()
    if manifest:
        (outdir / "manifest.json").write_text("{}", encoding="utf-8")
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'awaiting_review', outdir = ?, content_safety_flagged = ?, "
                 "wants_human_voice_over = ?, status_changed_at = ? WHERE id = ?",
                 (str(outdir), flagged, human_vo, time.time() - age, order["id"]))
    conn.commit()
    conn.close()
    return order["id"]


def _status(env, order_id):
    return env.db.get_order(order_id)["status"]


def test_a_parked_instant_ai_order_is_marked_ready_and_the_customer_is_told(env, wav_bytes, tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(env.app.worker, "notify_client_order_ready", lambda order: told.append(order["id"]))
    monkeypatch.setattr(rel, "A", env.app)
    order_id = _park(env, wav_bytes, tmp_path)
    assert rel.release() == [order_id]
    assert _status(env, order_id) == "ready_for_delivery" and told == [order_id]
    assert rel.release() == []                                              # nothing left the second time


def test_orders_a_person_was_asked_to_check_stay_in_review(env, wav_bytes, tmp_path, monkeypatch):
    monkeypatch.setattr(env.app.worker, "notify_client_order_ready", lambda order: None)
    monkeypatch.setattr(rel, "A", env.app)
    human = _park(env, wav_bytes, tmp_path, tier="human")
    flagged = _park(env, wav_bytes, tmp_path, flagged=1)
    voice = _park(env, wav_bytes, tmp_path, human_vo=1)
    assert rel.release() == []
    assert {_status(env, i) for i in (human, flagged, voice)} == {"awaiting_review"}


def test_a_fresh_resume_waits_a_moment_and_no_draft_is_not_shipped(env, wav_bytes, tmp_path, monkeypatch):
    monkeypatch.setattr(env.app.worker, "notify_client_order_ready", lambda order: None)
    monkeypatch.setattr(rel, "A", env.app)
    fresh = _park(env, wav_bytes, tmp_path, age=20)
    no_draft = _park(env, wav_bytes, tmp_path, manifest=False)
    assert rel.release() == []
    assert _status(env, fresh) == "awaiting_review" and _status(env, no_draft) == "awaiting_review"
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status_changed_at = ? WHERE id = ?", (time.time() - 600, fresh))
    conn.commit()
    conn.close()
    assert rel.release() == [fresh]
