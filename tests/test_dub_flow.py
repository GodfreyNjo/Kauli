"""The route a dubbing order takes: a person makes the transcript clean first, translation and voices then run by
themselves, and a person checks the dub in KeDApp. Instant AI dubs stay fully automatic."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import _staff, dub  # noqa: E402,F401
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from kauli import pipeline  # noqa: E402
from kauli.models import Job  # noqa: E402
from webapp import dub_flow  # noqa: E402


def _row(env, order_id, **fields):
    if fields:
        conn = env.db.get_conn()
        for key, value in fields.items():
            conn.execute(f"UPDATE orders SET {key} = ? WHERE id = ?", (value, order_id))   # noqa: S608 - test only
        conn.commit()
        conn.close()
    return env.db.get_order(order_id)


def test_a_human_checked_dub_stops_after_transcribing_until_a_person_approves_the_transcript(env, dub):
    order = _row(env, dub["id"], review_tier="human")
    calls = []
    runner = dub_flow.staged(order, lambda **kw: calls.append(kw))
    runner(audio_path="x", resume=False)
    assert dub_flow.stage(order) == "transcript" and calls[-1]["stop_after"] == "transcribe"


def test_instant_ai_reused_and_resumed_dubs_are_not_staged(env, dub):
    seen = []
    ai = _row(env, dub["id"], review_tier="ai")
    dub_flow.staged(ai, lambda **kw: seen.append(kw))(resume=False)
    reused = _row(env, dub["id"], review_tier="human", reuse_of="earlier")
    dub_flow.staged(reused, lambda **kw: seen.append(kw))(resume=False)
    resumed = _row(env, dub["id"], review_tier="human", reuse_of=None)
    dub_flow.staged(resumed, lambda **kw: seen.append(kw))(resume=True)
    assert dub_flow.stage(resumed) is None and all("stop_after" not in kw for kw in seen)
    assert not dub_flow.wants_transcript_first(ai) and not dub_flow.wants_transcript_first(reused)


def test_the_pipeline_stops_after_the_transcript_and_a_resumed_run_translates_and_voices_it(tmp_path, wav_bytes):
    audio = tmp_path / "clip.wav"
    audio.write_bytes(wav_bytes)
    out = tmp_path / "out"
    common = dict(audio_path=str(audio), outdir=str(out), asr="stub", mt="stub", tts="stub", source_lang="en",
                  target_lang="es", verbose=False)
    first = pipeline.run(stop_after="transcribe", **common)
    saved = Job.load(str(out / "manifest.json"))
    speech = [s for s in saved.segments if s.segment_type != "gap"]
    assert first.status == "transcribed" and speech and all(s.source_transcript for s in speech)
    assert not any(s.spoken or s.audio_path for s in speech)                      # nothing translated or voiced yet
    speech[0].source_edited_transcript = "A person made this line clean."
    saved.save(str(out / "manifest.json"))
    done = pipeline.run(resume=True, **common)
    lines = [s for s in done.segments if s.segment_type != "gap"]
    assert lines[0].source_final_text == "A person made this line clean."         # the person's words are translated
    assert all(s.audio_path for s in lines)


def test_approving_the_transcript_starts_translation_and_voices_and_then_the_dub_opens_in_kedapp(env, dub):
    order = _row(env, dub["id"], review_tier="human")
    dub_flow.staged(order, lambda **kw: None)(resume=False)
    _staff(env)
    started = []
    env.monkeypatch.setattr(env.app.worker, "submit_job", lambda oid, resume=False: started.append((oid, resume)))
    to_ereri = env.client.get(f"/staff/kedapp/{dub['id']}/editor", follow_redirects=False)
    assert "app=ereri" in to_ereri.headers["location"]
    assert env.client.get(f"/staff/orders/{dub['id']}/editor", follow_redirects=False).status_code != 303 or (
        "kedapp" not in env.client.get(f"/staff/orders/{dub['id']}/editor", follow_redirects=False).headers["location"])
    r = env.client.post(f"/staff/orders/{dub['id']}/approve", data={"next": ""}, follow_redirects=False)
    assert r.status_code == 303 and started == [(dub["id"], True)]
    after = env.db.get_order(dub["id"])
    assert after["status"] == "queued" and dub_flow.stage(after) == "dub"
    assert any("Transcript approved" in m["body"] for m in env.db.list_messages(dub["id"], include_internal=True))
    env.db.update_order_status(dub["id"], "awaiting_review")                       # voices made: it waits for a check
    assert env.client.get(f"/staff/orders/{dub['id']}/editor", follow_redirects=False).headers["location"] == (
        f"/staff/kedapp/{dub['id']}/editor")
    env.client.post(f"/staff/orders/{dub['id']}/approve", data={"next": ""}, follow_redirects=False)
    assert env.db.get_order(dub["id"])["status"] == "ready_for_delivery"            # the second approval delivers


def test_the_job_page_and_notifications_say_which_check_is_waiting(env, dub):
    order = _row(env, dub["id"], review_tier="human")
    dub_flow.staged(order, lambda **kw: None)(resume=False)
    assert "transcript" in dub_flow.review_note(order) and dub_flow.LABELS["transcript"] == "Transcript check"
    _staff(env)
    page = env.client.get(f"/staff/orders/{dub['id']}").text
    assert "Transcript check" in page and "Open Ereri" in page
    dub_flow._set(dub["id"], "dub")
    page = env.client.get(f"/staff/orders/{dub['id']}").text
    assert "Dub check" in page and "Open KeDApp" in page


def test_the_real_worker_takes_a_dub_through_both_stages_to_the_dub_check(env, dub):
    """Through the real worker: stop after transcribing, wait for a person, then translate and voice on approval."""
    from webapp import worker
    outdir = Path(dub["outdir"])
    for leftover in list(outdir.glob("*")):
        if leftover.is_file():
            leftover.unlink()
    _row(env, dub["id"], review_tier="human", asr="stub", mt="stub", tts="stub", status="queued")
    worker._run_job(dub["id"], is_retry=False)
    first = env.db.get_order(dub["id"])
    saved = Job.load(str(outdir / "manifest.json"))
    speech = [s for s in saved.segments if s.segment_type != "gap"]
    assert first["status"] == "awaiting_review" and dub_flow.stage(first) == "transcript"
    assert speech and all(s.source_transcript for s in speech) and not any(s.audio_path for s in speech)
    speech[0].source_edited_transcript = "A person made this clean."
    saved.save(str(outdir / "manifest.json"))
    _staff(env)
    env.monkeypatch.setattr(env.app.worker, "submit_job",
                            lambda oid, resume=False: worker._run_job(oid, is_retry=resume))
    env.client.post(f"/staff/orders/{dub['id']}/approve", data={"next": ""}, follow_redirects=False)
    second = env.db.get_order(dub["id"])
    done = Job.load(str(outdir / "manifest.json"))
    lines = [s for s in done.segments if s.segment_type != "gap"]
    assert second["status"] == "awaiting_review" and dub_flow.stage(second) == "dub"
    assert lines[0].source_final_text == "A person made this clean." and all(s.audio_path for s in lines)
    assert env.client.get(f"/staff/orders/{dub['id']}/editor", follow_redirects=False).headers["location"] == (
        f"/staff/kedapp/{dub['id']}/editor")
