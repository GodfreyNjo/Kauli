"""KeDApp end to end: dubbing jobs open in it from the ordinary Jobs routes, its editing API (text, windows, merge,
    split, retain,
volume, voices, find and replace), undo and redo, the media and waveforms, and the guide."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from kauli.models import Job, Segment  # noqa: E402
from webapp import kedapp_copy, kedapp_jobs, kedapp_render  # noqa: E402

LINES = [("Hola a todos.", 0, 3000), ("Bienvenidos al programa de hoy.", 3500, 7000),
         ("Gracias por escuchar.", 9000, 12000)]


def _staff(env, uid="s1"):
    env.db.get_or_create_user(uid, f"{uid}@example.com", "staff")
    user = {**dict(env.db.get_user(uid)), "client_scope_id": uid, "role": "staff"}
    env.monkeypatch.setattr(env.app, "current_user", lambda request: user)
    return user


@pytest.fixture
def dub(env, wav_bytes):
    """A finished dub waiting for a person: three lines with audio made by the stand-in voice."""
    order = env.order_from(env.place(wav_bytes))
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET service_level = 'dub', review_tier = 'human', status = 'awaiting_review', "
                 "tts = 'stub', target_lang = 'es', status_changed_at = strftime('%s','now'), "
                 "updated_at = strftime('%s','now') "
                 "WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    order = env.db.get_order(order["id"])
    kedapp_render.register(env.app)
    segs = [Segment(segment_id=f"s{i}", index=i, start_ms=a, end_ms=b, speaker_id="A" if i < 2 else "B",
                    edited_text=text, source_transcript=f"original {i}", budget_ms=b - a)
            for i, (text, a, b) in enumerate(LINES)]
    job = Job(segments=segs, source_duration_ms=15000, providers={"asr": "x", "mt": "x", "tts": "stub"},
              source_language="en", target_language="es")
    Path(order["outdir"]).mkdir(parents=True, exist_ok=True)
    for seg in job.segments:
        kedapp_render.resynthesize(order, job, seg, "standard")
    job.save(str(Path(order["outdir"]) / "manifest.json"))
    return order


def _api(env, order, path, body=None):
    return env.client.post(f"/staff/kedapp/{order['id']}/api/{path}", json=body or {})


def _state(env, order):
    return env.client.get(f"/staff/kedapp/{order['id']}/api/state").json()


def test_a_dub_opens_in_kedapp_from_the_ordinary_editor_route_and_a_transcript_does_not(env, dub, wav_bytes):
    transcript = env.order_from(env.place(wav_bytes + b"\x00" * 4))      # placed as the customer, before staff sign in
    _staff(env)
    r = env.client.get(f"/staff/orders/{dub['id']}/editor", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/staff/kedapp/{dub['id']}/editor"
    bypass = env.client.get(f"/staff/orders/{dub['id']}/editor?app=ereri", follow_redirects=False)
    assert bypass.status_code != 303 or "kedapp" not in bypass.headers["location"]
    r = env.client.get(f"/staff/orders/{transcript['id']}/editor", follow_redirects=False)
    assert "kedapp" not in r.headers.get("location", "")
    assert "Open KeDApp" in env.client.get(f"/staff/orders/{dub['id']}").text


def test_kedapp_has_no_tab_of_its_own_only_a_guide_beside_the_editor_guide(env, dub):
    _staff(env)
    page = env.client.get("/staff").text
    assert 'href="/staff/kedapp"' not in page and "KeDApp dubbing" not in page
    assert 'href="/staff/kedapp/guide"' in page and 'href="/staff/guide"' in page
    assert env.client.get("/staff/kedapp").status_code == 404


def test_the_editor_page_has_the_same_return_finish_and_message_actions_as_ereri(env, dub):
    _staff(env)
    page = env.client.get(f"/staff/kedapp/{dub['id']}/editor").text
    assert 'id="kd-app"' in page and "/static/kedapp/main.js" in page and "kedapp.css" in page
    assert f'action="/staff/orders/{dub["id"]}/return"' in page and 'value="wrong_language"' in page
    assert f'action="/staff/orders/{dub["id"]}/approve"' in page and "cannot be undone" in page
    assert f"/staff/orders/{dub['id']}/editor?app=ereri" in page
    for name in ("main", "core", "timeline", "player", "cards", "popovers", "shortcuts"):
        assert env.client.get(f"/static/kedapp/{name}.js").status_code == 200, name
    assert 'id="kd-back5"' in page and 'aria-label="Back 5 seconds and play"' in page            # hear it again
    js = env.client.get("/static/kedapp/main.js").text
    assert "player.playFrom(Math.max(0, player.timeMs() - 5000))" in js
    assert "id: 'back5'" in env.client.get("/static/kedapp/shortcuts.js").text
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'ready_for_delivery' WHERE id = ?", (dub["id"],))
    conn.commit()
    conn.close()
    finished = env.client.get(f"/staff/kedapp/{dub['id']}/editor").text
    assert 'id="kd-dlg-finish"' not in finished and 'id="kd-dlg-return"' not in finished   # nothing left to do


def test_only_staff_can_use_the_api_and_only_for_a_dub(env, dub, wav_bytes):
    transcript = env.order_from(env.place(wav_bytes + b"\x00" * 4))
    _staff(env)
    assert _state(env, dub)["order"]["id"] == dub["id"]
    assert env.client.get(f"/staff/kedapp/{transcript['id']}/api/state").status_code == 404
    env.monkeypatch.setattr(env.app, "current_user", lambda request: None)
    assert env.client.get(f"/staff/kedapp/{dub['id']}/api/state").status_code == 401


def test_state_describes_the_lines_speakers_level_and_makes_the_stems(env, dub):
    _staff(env)
    state = _state(env, dub)
    assert [s["text"] for s in state["segments"]] == [t for t, _, _ in LINES]
    assert [s["id"] for s in state["speakers"]] == ["A", "B"] and state["level"]["key"] == "standard"
    assert state["level"]["checklist"] and state["level"]["abilities"] and not state["level"]["emotion"]
    assert kedapp_render.stem_paths(dub)["voices"].exists() and state["segments"][0]["rate"] is not None


def test_the_review_level_can_be_changed_and_premium_allows_emotion(env, dub):
    _staff(env)
    assert _api(env, dub, "level", {"level": "premium"}).json()["level"] == "premium"
    assert kedapp_jobs.level_for(env.db.get_order(dub["id"])) == "premium"
    assert _state(env, dub)["level"]["emotion"] is True


def test_text_window_and_resynthesis_flow_and_the_flags_follow_them(env, dub):
    _staff(env)
    r = _api(env, dub, "segment/s0/text", {"text": "Hola a todos y a todas, bienvenidos.", "resynth": False}).json()
    assert r["segments"][0]["stale"] and r["history"]["can_undo"]
    seg = _api(env, dub, "segment/s0/resynth").json()["segments"][0]
    assert not seg["stale"] and seg["has_audio"] and seg["rate"]
    seg = _api(env, dub, "segment/s0/window", {"start_ms": 0, "end_ms": 6000}).json()["segments"][0]
    assert seg["end"] == 6000 and seg["stale"] and [f["code"] for f in seg["flags"]] == ["stale"]
    assert _api(env, dub, "segment/s0/window", {"start_ms": 0, "end_ms": 50}).status_code == 400


def test_merge_split_retain_volume_and_background(env, dub):
    _staff(env)
    r = _api(env, dub, "segment/s0/merge", {"direction": "next"}).json()
    assert r["removed"] == ["s1"] and "Hola a todos. Bienvenidos" in r["segments"][0]["text"]
    assert [f["code"] for f in r["segments"][0]["flags"]] == ["missing_audio"]
    assert _api(env, dub, "segment/s0/merge", {"direction": "next"}).status_code == 400      # another speaker next
    assert len(_api(env, dub, "segment/s0/split", {"position": len("Hola a todos.")}).json()["segments"]) == 2
    kept = _api(env, dub, "segment/s2/retain").json()["segments"][0]
    assert kept["retain"] and not kept["flags"]
    assert _api(env, dub, "segment/s2/volume", {"db": -6}).json()["segments"][0]["volume_db"] == -6.0
    bg = _api(env, dub, "background", {"start_ms": 1000, "end_ms": 4000, "db": -12}).json()["bg_regions"]
    assert bg == [{"start_ms": 1000, "end_ms": 4000, "db": -12.0}]
    assert _api(env, dub, "retained", {"start_ms": 12500, "end_ms": 14000}).json()["segments"][0]["retain"]
    voice = _api(env, dub, "segment/s2/restore").json()["segments"][0]
    assert not voice["retain"] and voice["flags"][0]["code"] == "missing_audio"


def test_undo_and_redo_bring_back_lines_and_the_audio_they_had(env, dub):
    _staff(env)
    _api(env, dub, "segment/s0/merge", {"direction": "next"})
    assert len(_state(env, dub)["segments"]) == 2
    back = _api(env, dub, "undo").json()
    assert back["label"] == "Merge lines" and len(_state(env, dub)["segments"]) == 3 and back["history"]["can_redo"]
    assert _api(env, dub, "redo").json()["ok"] and len(_state(env, dub)["segments"]) == 2
    assert _api(env, dub, "undo").json()["ok"] and _api(env, dub, "undo").json()["ok"] is False


def test_find_and_replace_marks_changed_lines_for_resynthesis(env, dub):
    _staff(env)
    assert _api(env, dub, "find", {"query": "gracias"}).json()["matches"] == [{"segment_id": "s2", "count": 1}]
    body = {"query": "Gracias", "new": "{v:Gracias|grasias}", "case": True}
    seg = _api(env, dub, "replace", body).json()["segments"][0]
    assert seg["id"] == "s2" and seg["stale"] and seg["written"] == "Gracias por escuchar."


def test_changing_a_speakers_voice_marks_their_lines_stale_and_unknown_voices_are_refused(env, dub):
    _staff(env)
    assert _api(env, dub, "speaker/A/voice", {"kind": "piper", "key": "nope"}).status_code == 400
    env.monkeypatch.setitem(env.app.PIPER_VOICES, "tmp", {"label": "Test voice", "path": "pyproject.toml"})
    r = _api(env, dub, "speaker/A/voice", {"kind": "piper", "key": "tmp"}).json()
    assert {s["id"] for s in r["segments"]} == {"s0", "s1"} and all(s["stale"] for s in r["segments"])
    assert next(sp for sp in r["speakers"] if sp["id"] == "A")["stale"] == 2
    done = _api(env, dub, "resynth-stale", {"speaker_id": "A"}).json()
    assert {s["id"] for s in done["segments"]} == {"s0", "s1"} and not any(s["stale"] for s in done["segments"])


def test_media_and_waveforms_are_served(env, dub):
    _staff(env)
    _state(env, dub)
    for stem in ("mix", "voices", "bed", "video"):
        assert env.client.get(f"/staff/kedapp/{dub['id']}/media/{stem}").status_code == 200, stem
    bars = env.client.get(f"/staff/kedapp/{dub['id']}/api/peaks?track=voices&bps=20").json()
    assert bars["bps"] == 20 and bars["peaks"]
    assert env.client.get(f"/staff/kedapp/{dub['id']}/api/peaks?track=source&bps=20").json()["peaks"]


def _from_youtube(env, order):
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET source_youtube_id = 'abc12345678' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()
    return env.db.get_order(order["id"])


def test_a_youtube_video_is_copied_onto_our_storage_by_the_system_and_youtube_stays_a_choice(env, dub, monkeypatch):
    _staff(env)
    media = _state(env, dub)["media"]
    assert media["youtube"] is None and media["copy"] is None                  # an uploaded file has nothing to copy
    order = _from_youtube(env, dub)

    def fake_fetch(video_id, dest_dir):
        dest = Path(dest_dir) / f"{video_id}_video.mp4"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"not really a video")
        return dest
    monkeypatch.setattr(env.app, "fetch_youtube_video", fake_fetch)
    media = _state(env, order)["media"]  # opening the editor starts the copy
    assert media["youtube"] == "abc12345678" and media["has_video"] and media["copy"] in ("saving", "ready")
    kedapp_copy.wait(order["id"])
    media = _state(env, order)["media"]
    assert media["copy"] == "ready" and media["youtube"] == "abc12345678"  # our copy plays; YouTube is a choice
    assert env.client.get(f"/staff/kedapp/{order['id']}/media/video").content == b"not really a video"


def test_a_failed_video_copy_is_not_retried_at_once_and_youtube_still_plays(env, dub, monkeypatch):
    _staff(env)
    order = _from_youtube(env, dub)
    calls = []

    def blocked(video_id, dest_dir):
        calls.append(video_id)
        raise RuntimeError("Sign in to confirm you're not a bot")
    monkeypatch.setattr(env.app, "fetch_youtube_video", blocked)
    _state(env, order)
    kedapp_copy.wait(order["id"])
    media = _state(env, order)["media"]
    assert media["copy"] == "failed" and media["youtube"] == "abc12345678" and media["has_video"]
    _state(env, order)
    assert len(calls) == 1                                                      # one try, then it waits


def test_the_editor_page_has_the_youtube_player_and_the_source_choice_but_no_save_button(env, dub):
    _staff(env)
    page = env.client.get(f"/staff/kedapp/{dub['id']}/editor").text
    assert 'id="kd-yt"' in page and 'id="kd-source"' in page and "Save a copy" not in page


def test_finishing_and_returning_use_the_same_order_routes_as_ereri(env, dub):
    _staff(env)
    _api(env, dub, "segment/s0/text", {"text": "Hola de nuevo.", "resynth": True})
    r = env.client.post(f"/staff/orders/{dub['id']}/return", data={"reason": "wrong_language", "note": "It is French."},
                        follow_redirects=False)
    assert r.status_code == 303 and env.db.get_order(dub["id"])["status"] == "editor_returned"
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET status = 'awaiting_review' WHERE id = ?", (dub["id"],))
    conn.commit()
    conn.close()
    kedapp_render.rebuild_mix(env.db.get_order(dub["id"]), env.app._load_job(env.db.get_order(dub["id"])))
    env.client.post(f"/staff/orders/{dub['id']}/approve", data={"next": ""}, follow_redirects=False)
    assert env.db.get_order(dub["id"])["status"] == "ready_for_delivery"
    assert kedapp_render.stem_paths(dub)["mix"].exists()


def test_the_guide_lists_every_shortcut_the_editor_has_and_says_how_jobs_open(env):
    _staff(env)
    page = env.client.get("/staff/kedapp/guide").text
    assert "KeDApp dubbing guide" in page and "Light review" in page and "Premium review" in page
    assert "a dub opens in KeDApp" in page and "Claim" not in page
    js = (Path(__file__).parent.parent / "webapp" / "static" / "kedapp" / "shortcuts.js").read_text(encoding="utf-8")
    labels = re.findall(r"label: '([^']+)'", js)
    assert len(labels) >= 20
    for label in labels:
        assert label in page, label


# ------------------------------------------------------------------ ElevenLabs, where it is needed
VOICE = "ABCDEFGHIJ1234"


@pytest.fixture
def eleven(env, monkeypatch):
    """ElevenLabs switched on with credits, and every request it receives recorded."""
    import httpx
    kedapp_render.register(env.app)
    monkeypatch.setenv("ELEVENLABS_DEFAULT_VOICE", "DEFAULTVOICE01")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.setattr(env.app, "_elevenlabs_configured", lambda: True)
    monkeypatch.setattr(env.app, "_elevenlabs_remaining_chars", lambda: 50000)
    monkeypatch.setattr(env.app, "_studio_languages", lambda: {"en", "sw", "es"})
    monkeypatch.setattr(env.app, "_premium_voices",
                        lambda force=False: [{"id": VOICE, "name": "Rachel", "description": "female"}])
    sent = []

    class Reply:
        status_code, content = 200, b"\x00\x00" * 12000

    monkeypatch.setattr(httpx, "post", lambda url, **kw: sent.append((url, kw["json"])) or Reply())
    return sent


def test_a_premium_job_has_emotion_lines_acted_by_elevenlabs_with_audio_tags(env, dub, eleven):
    _staff(env)
    _api(env, dub, "level", {"level": "premium"})
    _api(env, dub, "segment/s0/text", {"text": "Hola {e:soft} a todos.", "resynth": False})
    r = _api(env, dub, "segment/s0/resynth").json()
    assert r["ok"] and not r["segments"][0]["stale"]
    url, body = eleven[-1]
    assert url.endswith("/v1/text-to-speech/DEFAULTVOICE01") and body["model_id"] == "eleven_v3"
    assert "[soft]" in body["text"] and "{e:" not in body["text"]


def test_a_line_that_is_only_a_laugh_is_acted_not_refused(env, dub, eleven):
    _staff(env)
    _api(env, dub, "level", {"level": "premium"})
    _api(env, dub, "segment/s0/text", {"text": "{e:laughs}", "resynth": False})
    r = _api(env, dub, "segment/s0/resynth").json()
    assert r["ok"] and not r["segments"][0]["stale"]
    assert eleven[-1][1]["text"].startswith("[laughs]") and kedapp_render.has_words(eleven[-1][1]["text"]) is False


def test_one_line_the_voice_refuses_never_stops_the_rest_of_the_batch(env, dub, monkeypatch):
    _staff(env)
    env.monkeypatch.setitem(env.app.PIPER_VOICES, "tmp", {"label": "Test voice", "path": "pyproject.toml"})
    _api(env, dub, "speaker/A/voice", {"kind": "piper", "key": "tmp"})
    real = kedapp_render.resynthesize

    def refuse_s0(order, job, seg, level):
        if seg.segment_id == "s0":
            raise RuntimeError("ElevenLabs 400: request refused")
        return real(order, job, seg, level)
    monkeypatch.setattr(kedapp_render, "resynthesize", refuse_s0)
    done = _api(env, dub, "resynth-stale", {"speaker_id": "A"}).json()
    by_id = {s["id"]: s for s in done["segments"]}
    assert done["ok"] and by_id["s0"]["stale"] and not by_id["s1"]["stale"] and done["remaining"] == 0
    assert any("could not be voiced" in n and "request refused" in n for n in done["notices"])
    js = (Path(__file__).parent.parent / "webapp/static/kedapp/main.js").read_text(encoding="utf-8")
    assert "reply.remaining < before" in js                                     # the page stops asking when stuck


def test_a_standard_job_never_calls_elevenlabs_and_says_why_the_emotion_was_ignored(env, dub, eleven):
    _staff(env)
    _api(env, dub, "segment/s0/text", {"text": "Hola {e:soft} a todos.", "resynth": False})
    r = _api(env, dub, "segment/s0/resynth").json()
    assert eleven == [] and any("only for Premium" in n for n in r["notices"])
    assert r["segments"][0]["has_audio"] and not r["segments"][0]["stale"]


def test_when_elevenlabs_has_no_credits_the_standard_voice_speaks_and_the_editor_is_told(env, dub, eleven, monkeypatch):
    _staff(env)
    _api(env, dub, "level", {"level": "premium"})
    monkeypatch.setattr(env.app, "_elevenlabs_remaining_chars", lambda: 3)
    _api(env, dub, "segment/s0/text", {"text": "Hola {e:soft} a todos.", "resynth": False})
    r = _api(env, dub, "segment/s0/resynth").json()
    assert eleven == [] and any("no credits left" in n and "standard voice" in n for n in r["notices"])
    assert r["segments"][0]["has_audio"] and not r["segments"][0]["stale"]


def test_elevenlabs_voices_can_be_given_to_a_speaker_on_a_premium_job_only(env, dub, eleven):
    _staff(env)
    state = _state(env, dub)
    assert not [o for sp in state["speakers"] for o in sp["options"] if o["kind"] == "elevenlabs"]
    assert _api(env, dub, "speaker/A/voice", {"kind": "elevenlabs", "key": VOICE}).status_code == 400
    _api(env, dub, "level", {"level": "premium"})
    options = _state(env, dub)["speakers"][0]["options"]
    assert {"kind": "elevenlabs", "key": VOICE, "label": "Rachel (ElevenLabs, female)"} in options
    assert _api(env, dub, "speaker/A/voice", {"kind": "elevenlabs", "key": "NOTAVOICE0000"}).status_code == 400
    r = _api(env, dub, "speaker/A/voice", {"kind": "elevenlabs", "key": VOICE}).json()
    assert all(s["stale"] for s in r["segments"]) and next(sp for sp in r["speakers"] if sp["id"] == "A")["voice"] == (
        "Rachel (ElevenLabs)")
    _api(env, dub, "resynth-stale", {"speaker_id": "A"})
    assert eleven and all(url.endswith(f"/v1/text-to-speech/{VOICE}") for url, _ in eleven)


def test_a_premium_voice_order_is_never_quietly_spoken_by_another_voice(env, dub, eleven, monkeypatch):
    _staff(env)
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET tts = 'elevenlabs', dub_voice = ? WHERE id = ?", (f"elevenlabs:{VOICE}", dub["id"]))
    conn.commit()
    conn.close()
    monkeypatch.setattr(env.app, "_elevenlabs_remaining_chars", lambda: 3)
    _api(env, dub, "segment/s0/text", {"text": "Hola a todos.", "resynth": False})
    r = _api(env, dub, "segment/s0/resynth")
    assert r.status_code == 400 and "premium voice" in r.json()["error"]


# ------------------------------------------------- the rest of what the training shows
def test_lines_much_shorter_or_longer_than_the_original_get_an_early_or_late_hint(env, dub):
    _staff(env)
    short = _api(env, dub, "segment/s1/window", {"start_ms": 3500, "end_ms": 4300}).json()["segments"][0]
    _api(env, dub, "segment/s1/resynth")
    seg = next(s for s in _state(env, dub)["segments"] if s["id"] == "s1")
    assert short["stale"] and "ends_early" in [f["code"] for f in seg["flags"]]
    _api(env, dub, "segment/s0/window", {"start_ms": 0, "end_ms": 9000})
    _api(env, dub, "segment/s0/resynth")
    assert "runs_long" in [f["code"] for f in next(s for s in _state(env, dub)["segments"] if s["id"] == "s0")["flags"]]


def test_a_long_job_is_resynthesized_a_batch_at_a_time(env, dub, monkeypatch):
    from webapp import kedapp_api
    monkeypatch.setattr(kedapp_api, "BATCH", 2)
    _staff(env)
    for sid in ("s0", "s1", "s2"):
        _api(env, dub, f"segment/{sid}/text", {"text": f"Nueva linea {sid}.", "resynth": False})
    first = _api(env, dub, "resynth-stale").json()
    assert len(first["segments"]) == 2 and first["remaining"] == 1
    last = _api(env, dub, "resynth-stale").json()
    assert len(last["segments"]) == 1 and last["remaining"] == 0
    assert not any(s["stale"] for s in _state(env, dub)["segments"])


def test_an_editor_who_is_blocked_can_tell_the_team_by_email(env, dub, monkeypatch):
    _staff(env)
    sent = []
    from webapp import kedapp_api
    monkeypatch.setattr(kedapp_api.notifications, "notify_staff",
                        lambda subject, body, **kw: sent.append((subject, body)))
    assert _api(env, dub, "urgent", {"text": "The video will not play."}).json()["ok"]
    assert dub["id"][:8] in sent[0][0] and "will not play" in sent[0][1]


def test_a_voice_is_cloned_only_with_the_customers_consent_and_removed_at_delivery(env, dub, eleven, monkeypatch):
    import httpx
    from webapp import dub_flow, eleven_clones, kedapp_voices
    _staff(env)
    _api(env, dub, "level", {"level": "premium"})
    refused = _api(env, dub, "speaker/A/clone")
    assert refused.status_code == 400 and "consent" in refused.json()["error"]
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET voice_clone_consent_given_at = 1 WHERE id = ?", (dub["id"],))
    conn.commit()
    conn.close()
    monkeypatch.setattr(kedapp_voices, "MIN_SAMPLE_MS", 1000)               # the demo clip is short
    made, deleted = [], []

    class Added:
        status_code = 200
        def json(self): return {"voice_id": f"CLONE{len(made):06d}ABCD"}               # noqa: E704

    monkeypatch.setattr(eleven_clones.httpx, "post", lambda url, **kw: made.append(url) or Added())
    gone = type("Gone", (), {"status_code": 200})
    monkeypatch.setattr(eleven_clones.httpx, "delete", lambda url, **kw: deleted.append(url) or gone())
    monkeypatch.setattr(httpx, "get", lambda *a, **k: None, raising=False)
    first = _api(env, dub, "speaker/A/clone").json()
    sp = next(s for s in first["speakers"] if s["id"] == "A")
    assert sp["voice"] == "Cloned voice" and sp["cloned"] and all(s["stale"] for s in first["segments"])
    _api(env, dub, "speaker/A/clone")
    assert len(made) == 2 and len(deleted) == 1                                    # the replaced clone was removed
    assert dub_flow.release_clones(env.db.get_order(dub["id"])) == 1 and len(deleted) == 2
    assert next(s for s in _state(env, dub)["speakers"] if s["id"] == "A")["cloned"] is False


@pytest.fixture
def separation(env, monkeypatch):
    """Voice and music separation switched on, with a stand-in for the model that writes the two files."""
    import numpy as np
    from kauli.mixer import write_wav_mono
    from kauli.providers import separate
    calls = []

    def fake_split(src, vocals_out, background_out, max_seconds=None, runner=None):
        calls.append(src)
        write_wav_mono(vocals_out, np.full(24000, 0.2, dtype=np.float32), 24000)
        write_wav_mono(background_out, np.full(24000, 0.1, dtype=np.float32), 24000)
        return {"seconds": 1.0, "rate": 24000}
    monkeypatch.setattr(separate, "enabled", lambda: True)
    monkeypatch.setattr(separate, "split", fake_split)
    return calls, separate


def test_opening_a_dub_separates_the_original_voices_from_the_background_by_itself(env, dub, separation):
    from webapp import kedapp_separate
    calls, _ = separation
    _staff(env)
    assert _state(env, dub)["media"]["separation"] in ("working", "ready")           # opening it starts the work
    kedapp_separate.wait(dub["id"])
    media = _state(env, dub)["media"]
    assert media["separation"] == "ready" and len(calls) == 1
    for stem in ("vocals", "background"):
        assert env.client.get(f"/staff/kedapp/{dub['id']}/media/{stem}").status_code == 200, stem
    assert _state(env, dub)["media"]["separation"] == "ready" and len(calls) == 1    # not done twice
    assert env.client.get(f"/staff/kedapp/{dub['id']}/api/separation").json()["state"] == "ready"
    assert env.client.get(f"/staff/kedapp/{dub['id']}/api/peaks?track=source&bps=20").json()["peaks"]  # voices only


def test_a_failed_separation_says_why_and_the_editor_keeps_working_from_the_original(env, dub, separation):
    from webapp import kedapp_separate
    _, separate = separation

    def too_long(*args, **kwargs):
        raise separate.SeparationError("This recording is longer than 20 minutes, so it was not separated.")
    env.monkeypatch.setattr(separate, "split", too_long)
    _staff(env)
    _state(env, dub)
    kedapp_separate.wait(dub["id"])
    media = _state(env, dub)["media"]
    assert media["separation"] == "failed" and "longer than 20 minutes" in media["separation_note"]
    assert media["has_stems"]  # the dub and its stems are untouched


def test_when_separation_is_off_the_editor_says_nothing_and_starts_nothing(env, dub, monkeypatch):
    from kauli.providers import separate
    monkeypatch.setattr(separate, "enabled", lambda: False)
    _staff(env)
    media = _state(env, dub)["media"]
    assert media["separation"] == "off" and media["separation_note"] == ""


def test_an_editor_can_flag_a_line_and_clear_the_flag_and_it_changes_no_audio(env, dub):
    _staff(env)
    before = {s["id"]: s for s in _state(env, dub)["segments"]}
    assert not any(s["flagged"] for s in before.values())
    flagged = _api(env, dub, "segment/s1/flag", {"on": True}).json()
    assert flagged["ok"] and flagged["segments"][0]["flagged"] is True
    assert flagged["segments"][0]["stale"] is False                                  # a flag is only a mark
    assert [s["id"] for s in _state(env, dub)["segments"] if s["flagged"]] == ["s1"]
    assert _api(env, dub, "segment/s1/flag", {"on": False}).json()["segments"][0]["flagged"] is False
    assert not any(s["flagged"] for s in _state(env, dub)["segments"])


def test_resynthesizing_one_line_speaks_only_that_line_and_leaves_the_others_as_they_are(env, dub):
    _staff(env)
    _api(env, dub, "segment/s0/text", {"text": "Hola de nuevo."})
    _api(env, dub, "segment/s1/text", {"text": "Bienvenidos otra vez."})
    before = {s["id"]: s for s in _state(env, dub)["segments"]}
    assert before["s0"]["stale"] and before["s1"]["stale"]
    files = {s.segment_id: s.audio_path for s in Job.load(str(Path(dub["outdir"]) / "manifest.json")).segments}
    done = _api(env, dub, "segment/s0/resynth").json()
    assert [s["id"] for s in done["segments"]] == ["s0"]  # the reply is about that line alone
    after = {s["id"]: s for s in _state(env, dub)["segments"]}
    assert not after["s0"]["stale"] and after["s1"]["stale"] and after["s2"]["stale"] is False
    now = {s.segment_id: s.audio_path for s in Job.load(str(Path(dub["outdir"]) / "manifest.json")).segments}
    assert now["s0"] != files["s0"] and now["s1"] == files["s1"] and now["s2"] == files["s2"]


def test_what_a_voice_reads_is_what_is_in_the_box_and_only_a_real_name_is_left_out():
    from kauli.models import Segment
    named = Segment(segment_id="a", index=0, start_ms=0, end_ms=1000, edited_text="RIGATHI GACHAGUA: Thank you.",
                    source_transcript="x", budget_ms=1000)
    sentence = Segment(segment_id="b", index=1, start_ms=0, end_ms=1000, edited_text="Think about style: listen well.",
                       source_transcript="x", budget_ms=1000)
    assert kedapp_render._speakable(named) == "Thank you."  # the name is the speaker
    assert kedapp_render._speakable(sentence) == "Think about style: listen well."   # a sentence is all spoken


def test_a_speakers_name_can_be_typed_and_shows_on_all_their_lines_and_can_be_cleared(env, dub):
    _staff(env)
    reply = _api(env, dub, "speaker/A/name", {"name": "Amara Okafor"}).json()
    assert reply["ok"] and {s["id"] for s in reply["segments"]} == {"s0", "s1"}      # A speaks lines s0 and s1
    shown = {s["id"]: s for s in _state(env, dub)["segments"]}
    assert shown["s0"]["speaker_name"] == "Amara Okafor" and shown["s1"]["speaker_name"] == "Amara Okafor"
    assert shown["s2"]["speaker_name"] == "" and shown["s0"]["stale"] is False  # a name is only a label
    assert {sp["id"]: sp["name"] for sp in _state(env, dub)["speakers"]}["A"] == "Amara Okafor"
    assert _api(env, dub, "speaker/A/name", {"name": ""}).json()["ok"]
    assert _state(env, dub)["segments"][0]["speaker_name"] == ""


def test_a_speaker_name_in_front_of_the_words_is_changed_to_match_and_bad_names_are_refused(env, dub):
    _staff(env)
    _api(env, dub, "segment/s0/text", {"text": "MUSIMULIZI: Hola a todos."})
    assert _state(env, dub)["segments"][0]["speaker_name"] == "MUSIMULIZI"
    _api(env, dub, "speaker/A/name", {"name": "Narrator"})
    first = _state(env, dub)["segments"][0]
    assert first["speaker_name"] == "Narrator" and first["text"] == "Hola a todos."  # the box holds only the words
    assert _api(env, dub, "speaker/A/name", {"name": "Bad: name"}).status_code == 400
    assert _api(env, dub, "speaker/A/name", {"name": "x" * 41}).status_code == 400
    assert _api(env, dub, "speaker/NOBODY/name", {"name": "Amara"}).status_code == 400


def test_a_burst_of_typing_in_one_box_is_one_undo_step(env, dub):
    _staff(env)
    original = _state(env, dub)["segments"][0]["text"]
    for text in ("Hola", "Hola a", "Hola a todos los presentes"):  # saved at each pause
        assert _api(env, dub, "segment/s0/text", {"text": text}).json()["ok"]
    assert _state(env, dub)["segments"][0]["text"] == "Hola a todos los presentes"
    assert _api(env, dub, "undo").json()["ok"]
    assert _state(env, dub)["segments"][0]["text"] == original  # one undo takes it all back


def test_edits_to_different_lines_are_separate_undo_steps(env, dub):
    _staff(env)
    first = _state(env, dub)["segments"]
    _api(env, dub, "segment/s0/text", {"text": "Uno"})
    _api(env, dub, "segment/s1/text", {"text": "Dos"})
    _api(env, dub, "undo")
    now = {s["id"]: s["text"] for s in _state(env, dub)["segments"]}
    assert now["s0"] == "Uno" and now["s1"] == first[1]["text"]                      # only the second line was undone


def test_resynthesize_speaks_the_words_that_are_in_the_box_even_if_they_were_not_saved_yet(env, dub):
    _staff(env)
    before = Job.load(str(Path(dub["outdir"]) / "manifest.json")).segments[1].audio_path
    reply = _api(env, dub, "segment/s1/resynth", {"text": "Un texto completamente nuevo."}).json()
    assert reply["ok"] and reply["segments"][0]["text"] == "Un texto completamente nuevo."
    assert reply["segments"][0]["stale"] is False                                      # spoken in the same request
    job = Job.load(str(Path(dub["outdir"]) / "manifest.json"))
    assert job.segments[1].final_text == "Un texto completamente nuevo." and job.segments[1].audio_path != before
    assert _api(env, dub, "segment/s0/resynth").json()["ok"]  # no words: as before


# ------------------------------------------------------------------ one person under two labels, and Ereri's tools
def test_two_labels_for_one_person_are_merged_into_one_speaker_and_undo_brings_them_back(env, dub):
    _staff(env)
    _api(env, dub, "speaker/B/name", {"name": "Wanjiru"})
    reply = _api(env, dub, "speaker/B/merge", {"into": "A"}).json()
    assert reply["ok"] and {s["speaker"] for s in reply["segments"]} == {"A"}
    state = _state(env, dub)
    assert [sp["id"] for sp in state["speakers"]] == ["A"]
    assert all(s["speaker"] == "A" for s in state["segments"])
    assert _api(env, dub, "speaker/A/merge", {"into": "A"}).status_code == 400            # not into itself
    undone = _api(env, dub, "undo").json()
    assert undone["label"] == "Merge two speakers" and {s["id"] for s in undone["segments"]} == {"s2"}  # only it
    assert {sp["id"] for sp in _state(env, dub)["speakers"]} == {"A", "B"}


def test_each_speaker_can_be_heard_and_left_out_of_the_subtitles(env, dub):
    _staff(env)
    speakers = {sp["id"]: sp for sp in _state(env, dub)["speakers"]}
    assert speakers["B"]["lines"] == 1 and speakers["B"]["first_ms"] == 9000 and speakers["B"]["subtitled"]
    assert speakers["B"]["check"] is False                                  # a short job: no hint
    r = env.client.get(f"/staff/kedapp/{dub['id']}/api/speaker-sample?speaker=A")
    assert r.status_code == 200 and r.content[:4] == b"RIFF"
    assert env.client.get(f"/staff/kedapp/{dub['id']}/api/speaker-sample?speaker=Z").status_code == 404
    assert _api(env, dub, "speaker/B/subtitles", {"on": False}).json()["ok"]
    assert {sp["id"]: sp for sp in _state(env, dub)["speakers"]}["B"]["subtitled"] is False


def test_a_line_is_translated_again_from_the_original_and_spoken(env, dub, monkeypatch):
    _staff(env)
    from webapp import kedapp_api

    def fake(seg, mt, source, target, cps, all_segments=None):
        seg.spoken, seg.selected, seg.edited_text = "Hola de nuevo.", "spoken", None
    monkeypatch.setattr(kedapp_api, "translate_segment", fake)
    monkeypatch.setattr(kedapp_api, "get_mt", lambda name: object())
    reply = _api(env, dub, "segment/s1/retranslate").json()
    line = next(s for s in reply["segments"] if s["id"] == "s1")
    assert line["text"] == "Hola de nuevo." and not any(f["code"] == "stale" for f in line["flags"])
    assert reply["mix"] != []                                               # the new words were spoken and mixed in


def test_an_edit_remixes_only_its_stretch_and_the_page_is_told_which(env, dub):
    _staff(env)
    _state(env, dub)                                                        # the first mix is made whole
    reply = _api(env, dub, "segment/s0/volume", {"db": -6}).json()
    assert isinstance(reply["mix"], list) and reply["mix"] and reply["mix"][0][0] < 3000
    part = env.client.get(f"/staff/kedapp/{dub['id']}/api/peaks?track=voices&bps=20&from_ms=0&to_ms=3000").json()
    whole = env.client.get(f"/staff/kedapp/{dub['id']}/api/peaks?track=voices&bps=20").json()
    assert part["start"] == 0 and part["peaks"] == whole["peaks"][:len(part["peaks"])] and part["top"] == whole["top"]
    assert _api(env, dub, "segment/s0/text", {"text": "Hola."}).json()["mix"] == []      # typing changes no sound
