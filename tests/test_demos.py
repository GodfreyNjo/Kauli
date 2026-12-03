"""Demos: a prospect's short clip, the versions made of it, their scores and their approval."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import env, _staff  # noqa: E402,F401
from webapp import demo_media, demos, demos_db, sales_db  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is needed to cut and mark media")


def _start(env, **changes) -> str:
    form = {"client_name": "Ann Producer", "client_email": "ann@example.com", "company": "Film House",
            "source_lang": "sw", "target_lang": "en", "minutes": "1", **changes}
    reply = env.client.post("/staff/demos", data=form)
    assert reply.status_code == 303
    return reply.headers["location"].rsplit("/", 1)[-1]


def _demo(env, **changes) -> dict:
    _staff(env)
    return demos_db.get(_start(env, **changes))


def _recording(folder: Path, picture: bool = True) -> Path:
    target = folder / ("talk.mp4" if picture else "talk.wav")
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=8"]
    if picture:
        command += ["-f", "lavfi", "-i", "color=c=blue:s=320x240:d=8", "-shortest", "-pix_fmt", "yuv420p"]
    subprocess.run([*command, str(target)], check=True)
    return target


def _seconds(env, path) -> float:
    return env.app.probe_duration_minutes(str(path)) * 60


def _send_clip(env, demo: dict, source: Path, **changes):
    form = {"full_name": "Ann Producer", "rights": "1", "start": "0:02", **changes}
    with source.open("rb") as handle:
        return env.client.post(f"/d/{demo['token']}/upload", data=form, files={"recording": (source.name, handle)})


def test_demos_are_started_by_staff_only(env):
    assert env.client.get("/staff/demos").status_code == 303
    assert env.client.post("/staff/demos", data={"client_name": "x"}).headers["location"] == "/login"
    assert env.client.get("/d/not-a-demo").status_code == 404
    assert demos_db.everything() == []


def test_a_demo_needs_two_real_languages_and_never_a_kikuyu_voice(env):
    _staff(env)
    for target in ("sw", "ki", "zz"):
        form = {"client_name": "Ann", "client_email": "ann@example.com", "source_lang": "sw", "target_lang": target}
        assert "error=" in env.client.post("/staff/demos", data=form).headers["location"]
    demo = demos_db.get(_start(env, minutes="40"))
    assert demo["minutes_limit"] == demos.MAX_MINUTES
    page = env.client.get(f"/staff/demos/{demo['id']}")
    assert page.status_code == 200 and f"/d/{demo['token']}" in page.text
    assert "Film House" in env.client.get("/staff/demos").text


def test_the_prospect_page_is_private(env):
    page = env.client.get(f"/d/{_demo(env)['token']}")
    assert page.status_code == 200
    assert "noindex" in page.headers["x-robots-tag"] and page.headers["cache-control"] == "no-store"


def test_a_clip_is_refused_without_the_rights_confirmation(env, tmp_path):
    demo = _demo(env)
    source = tmp_path / "talk.mp3"
    source.write_bytes(b"not really sound")
    reply = _send_clip(env, demo, source, rights="")
    assert "problem=" in reply.headers["location"] and not demos_db.get(demo["id"])["clip_path"]


@needs_ffmpeg
def test_only_the_chosen_short_piece_of_their_file_is_kept(env, tmp_path):
    demo = _demo(env, minutes="0.05")                                # the least is half a minute
    assert _send_clip(env, demo, _recording(tmp_path)).headers["location"] == f"/d/{demo['token']}"
    kept = demos_db.get(demo["id"])
    assert kept["rights_name"] == "Ann Producer" and kept["clip_path"].endswith("clip.mp4")
    assert 5 < _seconds(env, kept["clip_path"]) < 7                  # 8 s from the 2 s mark
    assert not list(Path(kept["clip_path"]).parent.glob("upload*"))


def _with_clip(env, tmp_path) -> dict:
    demo = _demo(env)
    clip = demo_media.cut_clip(str(_recording(tmp_path)), demos._folder(demo), 0, 6)
    demos_db.update(demo["id"], {"clip_path": str(clip)})
    return demos_db.get(demo["id"])


def _version(env, demo: dict, level: str = "reviewed") -> dict:
    env.monkeypatch.setattr(env.app, "_pick_mt", lambda *args, **kwargs: ("stub", None))
    reply = env.client.post(f"/staff/demos/{demo['id']}/versions", data={"level": level, "label": "Warm voices"})
    assert reply.status_code == 303 and "Version+started" in reply.headers["location"]
    return demos_db.get(demo["id"])["variants"][-1]


def _give_dub(env, variant: dict) -> None:
    order = env.db.get_order(variant["order_id"])
    wav = Path(order["outdir"]) / f"dub_{order['target_lang']}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=500:duration=6", str(wav)],
                   check=True)


def _publish(env, demo: dict, variant: dict, checks=None):
    return env.client.post(f"/staff/demos/{demo['id']}/versions/{variant['id']}",
                           data={"checks": list(demos.CHECKS) if checks is None else checks, "publish": "1"})


@needs_ffmpeg
def test_a_version_is_a_staff_owned_job_that_costs_the_prospect_nothing(env, tmp_path):
    demo = _with_clip(env, tmp_path)
    variant = _version(env, demo)
    order = env.db.get_order(variant["order_id"])
    assert order["client_id"] == demo["created_by"]
    assert order["service_level"] == "dub" and order["review_tier"] == "human" and order["cost_usd"] == 0
    assert order["folder_name"] == "Demos" and order["audio_path"] == demo["clip_path"]


@needs_ffmpeg
def test_the_prospect_sees_a_version_only_after_every_check(env, tmp_path):
    demo = _with_clip(env, tmp_path)
    variant = _version(env, demo)
    _give_dub(env, variant)
    some = _publish(env, demo, variant, checks=["names"])
    assert "Tick" in some.headers["location"] and not demos_db.get(demo["id"])["variants"][0]["sample"]
    _publish(env, demo, variant)
    assert demos_db.get(demo["id"])["variants"][0]["sample"].endswith(".mp4")
    assert "Warm voices" in env.client.get(f"/d/{demo['token']}").text
    sample = env.client.get(f"/d/{demo['token']}/sample/{variant['id']}")
    assert sample.status_code == 200 and sample.headers["content-type"] == "video/mp4"


@needs_ffmpeg
def test_scores_then_approval_make_a_draft_quote(env, tmp_path):
    demo = _with_clip(env, tmp_path)
    variant = _version(env, demo, "professional")
    _give_dub(env, variant)
    _publish(env, demo, variant)
    token = demo["token"]
    env.client.post(f"/d/{token}/score/{variant['id']}", data={"voices": "5", "timing": "9", "comment": "Lovely"})
    scored = demos_db.get(demo["id"])["variants"][0]
    assert scored["scores"] == {"voices": 5} and scored["comment"] == "Lovely"
    answer = {"variant": variant["id"], "full_name": "Ann Producer", "minutes": "24", "episodes": "10"}
    assert env.client.post(f"/d/{token}/approve", data=answer).status_code == 303
    approved = demos_db.get(demo["id"])
    quote = sales_db.get_quote(approved["quote_id"])
    assert approved["approved_name"] == "Ann Producer" and quote["status"] == "draft"
    assert quote["lines"][0]["minutes"] == 24 and quote["lines"][0]["episodes"] == 10
    env.client.post(f"/d/{token}/approve", data=answer)              # a second approval changes nothing
    assert demos_db.get(demo["id"])["quote_id"] == approved["quote_id"]
    assert "Approved by Ann Producer" in env.client.get(f"/d/{token}").text


@needs_ffmpeg
def test_demos_are_removed_after_thirty_days(env, tmp_path):
    demo = _with_clip(env, tmp_path)
    outdir = Path(env.db.get_order(_version(env, demo)["order_id"])["outdir"])
    assert demos.sweep() == 0
    assert demos.sweep(time.time() + (demos_db.DAYS_KEPT + 1) * 86400) == 1
    gone = demos_db.get(demo["id"])
    assert gone["expired"] and not outdir.exists() and not Path(demo["clip_path"]).exists()
    assert env.client.get(f"/d/{demo['token']}").status_code == 404


@needs_ffmpeg
def test_a_sound_only_file_makes_a_sound_only_sample(env, tmp_path):
    source = _recording(tmp_path, picture=False)
    clip = demo_media.cut_clip(str(source), tmp_path, 0, 4)
    assert clip.name == "clip.m4a"
    made = demo_media.sample(str(clip), str(source), tmp_path / "sample_x")     # the 8 s recording stands in as the dub
    assert made.suffix == ".m4a" and _seconds(env, made) > 7


def test_the_quote_form_asks_whether_a_demo_is_wanted(env):
    assert 'name="wants_demo" value=""' in env.client.get("/dubbing/quote").text            # kept past step one
    assert 'name="wants_demo" value="1"' in env.client.get("/dubbing/quote?demo=1").text
    assert "/dubbing/quote?demo=1" in env.client.get("/dubbing").text
