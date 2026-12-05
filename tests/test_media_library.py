"""Staff > Resources > Media library: every piece with each of its tracks, staff only, files served only from the
list, any playable file sent through the pipeline as an ordinary staff job, and fixed versions added beside the rest."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import media_library  # noqa: E402


def _library(env, tmp_path, wav):
    item = env.db.DB_PATH.parent / "media_library" / "promo-dubbing"
    item.mkdir(parents=True)
    (item / "voice.wav").write_bytes(wav)
    (item / "promo.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"\0" * 64)
    (item / "sources.zip").write_bytes(b"PK\x05\x06" + b"\0" * 18)
    files = [{"file": "promo.mp4", "label": "Video", "role": "video"},
             {"file": "voice.wav", "label": "Voice only", "role": "voice"},
             {"file": "sources.zip", "label": "Every source file", "role": "sources"}]
    (item.parent / "library.json").write_text(json.dumps({"items": [
        {"slug": "promo-dubbing", "title": "Dubbing promo", "group": "Promos", "kind": "video", "about": "x",
         "files": files}]}), encoding="utf-8")
    demo = tmp_path / "demo"
    demo.mkdir()
    (demo / "src-call.mp3").write_bytes(b"ID3" + b"\0" * 64)
    (demo / "in-call-es.mp3").write_bytes(b"ID3" + b"\0" * 64)
    env.monkeypatch.setattr(media_library, "DEMO_DIR", demo)


def _as(env, role):
    env.monkeypatch.setattr(env.app, "current_user",
                            lambda request: {**dict(env.db.get_user("u1")), "role": role, "client_scope_id": "u1"})


def test_only_staff_see_the_library_and_its_files(env, tmp_path, wav_bytes):
    _library(env, tmp_path, wav_bytes)
    assert env.client.get("/staff/resources/media").status_code == 303
    assert env.client.get("/staff/resources/media/promo-dubbing/1").status_code == 303
    assert env.client.post("/staff/resources/media/promo-dubbing/pipeline", data={"file_index": 1}).status_code == 303
    assert env.submitted == []


def test_every_track_is_listed_played_and_downloaded(env, tmp_path, wav_bytes):
    _library(env, tmp_path, wav_bytes)
    _as(env, "staff")
    page = env.client.get("/staff/resources/media").text
    for words in ("Dubbing promo", "Voice only", "Every source file", "Support call demo", "Spanish version",
                  "Original recording", "Send to the pipeline", "Add a file"):
        assert words in page, words
    r = env.client.get("/staff/resources/media/promo-dubbing/1")
    assert r.status_code == 200 and "attachment" not in r.headers.get("content-disposition", "")
    r = env.client.get("/staff/resources/media/promo-dubbing/2?download=1")
    assert 'attachment; filename="promo-dubbing-sources.zip"' in r.headers["content-disposition"]
    assert env.client.get("/staff/resources/media/promo-dubbing/9").status_code == 404
    assert env.client.get("/staff/resources/media/..%2F..%2Ftest.db/0").status_code == 404
    assert 'href="/staff/resources/media"' in env.client.get("/staff/resources").text


def test_a_file_goes_through_the_pipeline_as_a_staff_job(env, tmp_path, wav_bytes):
    _library(env, tmp_path, wav_bytes)
    _as(env, "staff")
    r = env.client.post("/staff/resources/media/promo-dubbing/pipeline",
                        data={"file_index": 1, "service": "transcribe", "source_lang": "en", "target_lang": "es",
                              "level": "reviewed"})
    order_id = r.headers["location"].split("started=")[1].split("#")[0]
    order = env.db.get_order(order_id)
    assert order["client_id"] == "u1" and order["folder_name"] == "Media library" and env.submitted == [order_id]
    assert order["service_level"] == "transcribe" and order["review_tier"] == "human"
    assert order["target_lang"] == "en" and Path(order["audio_path"]).is_file()        # a copy: the original stays
    assert order["original_filename"] == "Dubbing promo - Voice only.wav"
    page = env.client.get("/staff/resources/media").text
    assert f'href="/staff/orders/{order_id}"' in page and "Transcript, Reviewed: Voice only" in page


def test_the_pipeline_refuses_what_cannot_run(env, tmp_path, wav_bytes):
    _library(env, tmp_path, wav_bytes)
    _as(env, "staff")
    same = env.client.post("/staff/resources/media/promo-dubbing/pipeline",
                           data={"file_index": 1, "service": "dub", "source_lang": "en", "target_lang": "en"})
    assert "error=Choose+a+different+language" in same.headers["location"]
    zipped = env.client.post("/staff/resources/media/promo-dubbing/pipeline",
                             data={"file_index": 2, "service": "transcribe"})
    assert "error=" in zipped.headers["location"] and env.submitted == []                # a zip cannot be played


def test_a_fixed_version_is_added_beside_the_others(env, tmp_path, wav_bytes):
    _library(env, tmp_path, wav_bytes)
    _as(env, "staff")
    r = env.client.post("/staff/resources/media/promo-dubbing/add", data={"label": "Fixed Spanish dub"},
                        files={"file": ("fixed.wav", wav_bytes, "audio/wav")})
    assert r.status_code == 303 and "error" not in r.headers["location"]
    page = env.client.get("/staff/resources/media").text
    assert "Fixed Spanish dub" in page and "Added by" in page and "Voice only" in page     # nothing replaced
    assert env.client.get("/staff/resources/media/promo-dubbing/3").status_code == 200
