"""An order made from a link or an uploaded file is set up in the background: the request answers at once, the page
follows the job, Cancel works until the order is priced, and a problem comes back in plain words."""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import intake  # noqa: E402

STATIC = Path(__file__).parent.parent / "webapp" / "static"
LINK = {"source_lang": "en", "target_lang": "en", "service_level": "transcribe", "review_tier": "ai",
        "youtube_url": "https://www.youtube.com/watch?v=abc12345678"}
ASK = {"headers": {"X-Kauli-Intake": "1"}}


def _wait(env, job_id, states=("working",), seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        got = env.client.get(f"/account/intakes/{job_id}").json()
        if got["state"] not in states:
            return got
        time.sleep(0.05)
    raise AssertionError("the job did not finish")


def _fetches(wav_bytes, gate=None, seen=None):
    def fetch(url, dest):
        if seen is not None:
            seen.append(dest)
        if gate is not None:
            gate.wait(10)
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / "clip.wav"
        path.write_bytes(wav_bytes)
        return path, "clip.wav", "abc12345678"
    return fetch


def test_without_the_window_header_the_order_is_still_made_in_the_request(env, wav_bytes):
    env.monkeypatch.setattr(env.app, "_download_youtube", _fetches(wav_bytes))
    r = env.client.post("/account/orders", data=LINK)
    assert r.status_code == 303 and "/account/orders/" in r.headers["location"]


def test_a_link_is_answered_at_once_and_the_order_appears_when_the_set_up_is_done(env, wav_bytes):
    gate = threading.Event()
    env.monkeypatch.setattr(env.app, "_download_youtube", _fetches(wav_bytes, gate))
    r = env.client.post("/account/orders", data=LINK, **ASK)
    assert r.status_code == 202 and r.json()["intake"]
    job = r.json()["intake"]
    assert env.client.get(f"/account/intakes/{job}").json()["state"] == "working"        # still fetching: no order yet
    assert env.db.list_orders_for_client("u1") == []
    gate.set()
    done = _wait(env, job)
    assert done["state"] == "done" and done["url"].startswith("/account/orders/")
    assert len(env.db.list_orders_for_client("u1")) == 1


def test_a_problem_comes_back_in_plain_words_and_nothing_is_created(env):
    def fail(url, dest):
        raise RuntimeError("ERROR: Private video. Sign in if you've been granted access")
    env.monkeypatch.setattr(env.app, "_download_youtube", fail)
    job = env.client.post("/account/orders", data=LINK, **ASK).json()["intake"]
    got = _wait(env, job)
    assert got["state"] == "failed" and "private" in got["message"].lower() and "Traceback" not in got["message"]
    assert env.db.list_orders_for_client("u1") == []


def test_cancelling_stops_the_set_up_before_anything_is_priced_and_removes_what_came_in(env, wav_bytes):
    gate, seen = threading.Event(), []
    fetch = intake._tracked(_fetches(wav_bytes, gate, seen), "fetch", lambda a: a[1])
    env.monkeypatch.setattr(env.app, "_download_youtube", fetch)
    job = env.client.post("/account/orders", data=LINK, **ASK).json()["intake"]
    time.sleep(0.2)
    assert env.client.post(f"/account/intakes/{job}/cancel").json()["cancelled"] is True
    gate.set()
    time.sleep(0.5)
    assert env.client.get(f"/account/intakes/{job}").json()["state"] == "cancelled"
    assert env.db.list_orders_for_client("u1") == []                         # no order, so nothing reserved or charged
    assert seen and not seen[0].exists()                                    # the fetched file was taken away again


def test_once_the_order_is_priced_it_is_too_late_to_cancel(env, wav_bytes):
    env.monkeypatch.setattr(env.app, "_download_youtube", _fetches(wav_bytes))
    job = env.client.post("/account/orders", data=LINK, **ASK).json()["intake"]
    done = _wait(env, job)
    assert done["state"] == "done"
    again = env.client.post(f"/account/intakes/{job}/cancel").json()
    assert again["cancelled"] is False and again["state"] == "done"
    assert len(env.db.list_orders_for_client("u1")) == 1


def test_pressing_submit_twice_follows_the_same_job_not_a_second_order(env, wav_bytes):
    gate = threading.Event()
    env.monkeypatch.setattr(env.app, "_download_youtube", _fetches(wav_bytes, gate))
    data = {**LINK, "idempotency_key": "one-press"}
    first = env.client.post("/account/orders", data=data, **ASK).json()["intake"]
    second = env.client.post("/account/orders", data=data, **ASK).json()["intake"]
    assert first == second
    gate.set()
    _wait(env, first)
    assert len(env.db.list_orders_for_client("u1")) == 1


def test_a_job_that_is_not_yours_or_not_known_is_not_found(env):
    assert env.client.get("/account/intakes/doesnotexist").status_code == 404
    assert env.client.post("/account/intakes/doesnotexist/cancel").status_code == 404


def test_a_form_without_a_link_or_uploaded_file_is_never_deferred(env, wav_bytes):
    r = env.place(wav_bytes)                                           # a file posted with the request itself
    assert r.status_code == 303
    plain = {"source_lang": "en", "target_lang": "en", "service_level": "transcribe", "review_tier": "ai"}
    r = env.client.post("/account/orders", data=plain, **ASK)
    assert r.status_code == 200 and "Choose a file or paste a YouTube link" in r.text


def test_the_window_follows_the_job_and_offers_cancel():
    js = (STATIC / "client_wizard.js").read_text(encoding="utf-8")
    assert 'setRequestHeader("X-Kauli-Intake", "1")' in js and "xhr.status === 202" in js
    assert '"/account/intakes/" + id' in js and '"/cancel"' in js and 'cancel.className = "wup-cancel"' in js
    assert "resumeIntake();" in js and 'kT("We lost track of this one.' in js
    assert ".wup-cancel" in (STATIC / "style.css").read_text(encoding="utf-8")
