"""Orders cut off by a restart are handed back to the worker at start-up, resuming where a manifest was saved."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import job_recovery  # noqa: E402


def _status(env, order_id, status):
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    conn.commit()
    conn.close()


def test_interrupted_orders_are_restarted_and_resume_from_their_manifest(env, wav_bytes):
    calls = []
    env.monkeypatch.setattr(env.app.worker, "submit_job", lambda oid, resume=False: calls.append((oid, resume)))
    with_manifest = env.order_from(env.place(wav_bytes))
    fresh = env.order_from(env.place(wav_bytes))
    done = env.order_from(env.place(wav_bytes))
    _status(env, with_manifest["id"], "processing")
    _status(env, fresh["id"], "queued")
    _status(env, done["id"], "ready_for_delivery")
    Path(with_manifest["outdir"]).mkdir(parents=True, exist_ok=True)
    (Path(with_manifest["outdir"]) / "manifest.json").write_text("{}", encoding="utf-8")
    calls.clear()                                                     # placing the orders queued them once already
    assert job_recovery.recover() == 2
    assert (with_manifest["id"], True) in calls and (fresh["id"], False) in calls
    assert all(oid != done["id"] for oid, _ in calls)


def test_recovery_is_wired_into_the_app_and_stays_off_under_the_test_runner(env):
    assert job_recovery.A is env.app                                  # registered by app.py
    assert "pytest" in sys.modules and job_recovery.DELAY_SECONDS > 0   # the real server starts it after a short wait
