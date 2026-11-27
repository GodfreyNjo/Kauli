"""A provider chosen on an order page: asked "this order or next orders"; for this order the voices are made again."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import _staff, dub  # noqa: E402,F401
from test_order_flow import env, wav_bytes  # noqa: E402,F401
from webapp import kedapp_render, provider_apply, provider_health  # noqa: E402


def _use_azure(env, order):
    conn = env.db.get_conn()
    conn.execute("UPDATE orders SET tts = 'azure' WHERE id = ?", (order["id"],))
    conn.commit()
    conn.close()


def _apply(env, order, kind="tts", provider="piper"):
    return env.client.post(f"/staff/orders/{order['id']}/apply-provider", data={"kind": kind, "provider": provider},
                           follow_redirects=False)


def test_choosing_this_order_moves_it_to_the_provider_and_makes_every_voice_line_again(env, dub, monkeypatch):
    _staff(env)
    _use_azure(env, dub)
    monkeypatch.setattr(provider_health, "valid_switch", lambda order, kind, name: None)
    seen = {}

    def fake_resynthesize(order, job, level, only_speaker=None, limit=None):
        stale = [s for s in job.segments if s.audio_stale and not s.retain_original and s.segment_type != "gap"]
        seen.setdefault("order_provider", order["tts"])
        seen.setdefault("stale", sorted(s.segment_id for s in stale))
        for seg in stale[:limit]:
            seg.audio_stale = False
        return [s.segment_id for s in stale[:limit]]
    monkeypatch.setattr(kedapp_render, "resynthesize_stale", fake_resynthesize)
    monkeypatch.setattr(kedapp_render, "rebuild_mix", lambda order, job: seen.setdefault("mixed", True))
    reply = _apply(env, dub)
    assert reply.status_code == 303 and "notice=" in reply.headers["location"]
    assert "working=Piper" in reply.headers["location"]            # the page then asks whether this tab is still needed
    provider_apply.wait(dub["id"])
    assert env.db.get_order(dub["id"])["tts"] == "piper"                      # the order keeps the new provider
    assert seen["order_provider"] == "piper" and seen["stale"] == ["s0", "s1", "s2"] and seen["mixed"]
    notes = " ".join(m["body"] for m in env.db.list_messages(dub["id"], True))
    assert "switched to Piper" in notes and "The voice lines are ready with Piper" in notes


def test_a_dubbing_switch_for_an_order_with_no_ai_voices_is_refused_and_changes_nothing(env, dub, monkeypatch):
    _staff(env)
    monkeypatch.setattr(provider_health, "valid_switch", lambda order, kind, name: None)
    reply = _apply(env, dub)  # the fixture order has the stand-in voice
    assert reply.status_code == 303 and "error=" in reply.headers["location"]
    assert env.db.get_order(dub["id"])["tts"] == "stub"


def test_the_order_page_asks_this_order_or_next_orders_and_the_models_page_does_not(env, dub):
    _staff(env)
    page = env.client.get(f"/staff/orders/{dub['id']}").text
    assert 'id="pf-ask"' in page and "This order" in page and "Next orders" in page
    assert 'id="pf-working"' in page and "Close this tab" in page
    assert f"/staff/orders/{dub['id']}/apply-provider" in page
    assert 'id="pf-ask"' not in env.client.get("/staff/models").text


ELEVEN_VOICES = [
    {"id": "adamAAAAAAAA1", "name": "Adam", "gender": "male", "accent": "american", "use_case": "conversational"},
    {"id": "rachelBBBBBB2", "name": "Rachel", "gender": "female", "accent": "american", "use_case": "conversational"},
]


def _eleven(env, order, monkeypatch, consent=True):
    """The order is ready for ElevenLabs: switched on, a man and a woman speaking, the customer's consent given."""
    from kauli import speaker_gender
    _use_azure(env, order)
    if consent:
        conn = env.db.get_conn()
        conn.execute("UPDATE orders SET voice_clone_consent_given_at = '2026-11-01' WHERE id = ?", (order["id"],))
        conn.commit()
        conn.close()
    monkeypatch.setattr(provider_health, "valid_switch", lambda order, kind, name: None)
    monkeypatch.setattr(env.app, "_elevenlabs_configured", lambda: True)
    monkeypatch.setattr(env.app, "_premium_voices", lambda force=False: ELEVEN_VOICES)
    monkeypatch.setattr(speaker_gender, "estimate_speaker_genders", lambda job, path: {"A": "male", "B": "female"})
    monkeypatch.setattr(kedapp_render, "resynthesize_stale", lambda order, job, level, **kwargs: [])
    monkeypatch.setattr(kedapp_render, "rebuild_mix", lambda order, job: None)


def _manifest(order):
    from kauli.models import Job
    return Job.load(str(Path(order["outdir"]) / "manifest.json"))


def test_switching_to_elevenlabs_gives_each_speaker_the_voice_that_fits_them(env, dub, monkeypatch):
    _staff(env)
    _eleven(env, dub, monkeypatch)
    assert _apply(env, dub, provider="elevenlabs").status_code == 303
    provider_apply.wait(dub["id"])
    names = _manifest(dub).speaker_voice_names
    assert names["A"] == "elevenlabs:adamAAAAAAAA1" and names["B"] == "elevenlabs:rachelBBBBBB2"
    notes = " ".join(m["body"] for m in env.db.list_messages(dub["id"], True))
    assert "A speaks as Adam" in notes and "B speaks as Rachel" in notes


def test_asking_to_clone_clones_each_speaker_and_falls_back_to_a_fitting_voice_where_it_cannot(
        env, dub, monkeypatch):
    from kauli.dub_ops import OpError
    from webapp import kedapp_voices
    _staff(env)
    _eleven(env, dub, monkeypatch)
    cloned = []

    def fake_clone(order, job, speaker_id, level):
        if speaker_id == "B":
            raise OpError("There is not enough clear speech from this speaker to clone the voice.")
        cloned.append(speaker_id)
        job.speaker_clones[speaker_id] = "cloneVoiceId0001"
        job.speaker_voice_names[speaker_id] = kedapp_voices.PREFIX + "cloneVoiceId0001"
        return "cloneVoiceId0001"
    monkeypatch.setattr(kedapp_voices, "clone_speaker", fake_clone)
    env.client.post(f"/staff/orders/{dub['id']}/apply-provider",
                    data={"kind": "tts", "provider": "elevenlabs", "clone": "1"}, follow_redirects=False)
    provider_apply.wait(dub["id"])
    job = _manifest(dub)
    assert cloned == ["A"] and job.speaker_clones == {"A": "cloneVoiceId0001"}
    assert job.speaker_voice_names["A"] == "elevenlabs:cloneVoiceId0001"            # A has their own voice
    assert job.speaker_voice_names["B"] == "elevenlabs:rachelBBBBBB2"              # B could not be cloned
    notes = " ".join(m["body"] for m in env.db.list_messages(dub["id"], True))
    assert "B was not cloned" in notes


def test_cloning_is_refused_without_the_customers_consent_and_the_order_is_not_changed(env, dub, monkeypatch):
    _staff(env)
    _eleven(env, dub, monkeypatch, consent=False)
    reply = env.client.post(f"/staff/orders/{dub['id']}/apply-provider",
                            data={"kind": "tts", "provider": "elevenlabs", "clone": "1"}, follow_redirects=False)
    assert reply.status_code == 303 and "error=" in reply.headers["location"]
    assert env.db.get_order(dub["id"])["tts"] == "azure"
    page = env.client.get(f"/staff/orders/{dub['id']}").text
    assert "pf-ask-voices" in page and "consent for voice cloning" in page


def test_a_standard_dub_can_be_moved_to_elevenlabs_but_new_orders_are_not_all_sent_there(env, dub, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk_test")
    _use_azure(env, dub)
    order = env.db.get_order(dub["id"])
    assert provider_health.valid_switch(order, "tts", "elevenlabs") is None       # staff may choose it for an order
    stand_in = {"source_lang": "en", "target_lang": "en", "asr": None, "mt": None, "tts": None}
    names = [a["name"] for a in provider_health.alternatives(stand_in, "tts")]
    assert "elevenlabs" not in names                                    # nor the default for every new order
    monkeypatch.setattr(provider_health, "_elevenlabs_languages", lambda: {"en", "sw"})
    assert provider_health.valid_switch(order, "tts", "elevenlabs") == "ElevenLabs cannot take this language pair."


def test_switching_away_keeps_the_audio_and_switching_back_reuses_it_without_making_it_again(env, dub, monkeypatch):
    _staff(env)
    _use_azure(env, dub)
    monkeypatch.setattr(provider_health, "valid_switch", lambda order, kind, name: None)
    made = []

    def fake_resynthesize(order, job, level, only_speaker=None, limit=None):
        done = []
        for seg in job.segments:
            if seg.audio_stale and not seg.retain_original and seg.segment_type != "gap" and len(done) < (limit or 99):
                path = Path(order["outdir"]) / "segments" / f"{seg.segment_id}_{order['tts']}_new.wav"
                path.write_bytes(b"audio")
                seg.audio_path, seg.audio_stale = str(path), False
                made.append((order["tts"], seg.segment_id))
                done.append(seg.segment_id)
        return done
    monkeypatch.setattr(kedapp_render, "resynthesize_stale", fake_resynthesize)
    monkeypatch.setattr(kedapp_render, "rebuild_mix", lambda order, job: None)
    original = {s.segment_id: s.audio_path for s in _manifest(dub).segments}

    _apply(env, dub, provider="piper")                                  # away from azure: piper makes every line
    provider_apply.wait(dub["id"])
    assert sorted(m for m in made if m[0] == "piper") == [("piper", "s0"), ("piper", "s1"), ("piper", "s2")]
    on_piper = {s.segment_id: s.audio_path for s in _manifest(dub).segments}
    assert all("piper_new" in p for p in on_piper.values()) and "azure" in _manifest(dub).provider_audio

    made.clear()
    _apply(env, dub, provider="azure")                                  # back to azure: nothing is made again
    provider_apply.wait(dub["id"])
    assert made == []
    assert {s.segment_id: s.audio_path for s in _manifest(dub).segments} == original

    _apply(env, dub, provider="piper")                                  # and back to piper: reused too
    provider_apply.wait(dub["id"])
    assert made == [] and {s.segment_id: s.audio_path for s in _manifest(dub).segments} == on_piper
    notes = " ".join(m["body"] for m in env.db.list_messages(dub["id"], True))
    assert "Reused 3 of 3 lines" in notes


def test_a_line_edited_while_on_another_provider_is_made_again_and_the_rest_are_reused(env, dub, monkeypatch):
    from kauli import provider_audio
    job = _manifest(dub)
    provider_audio.keep(job, "azure", kedapp_render.audio_fingerprint)
    job.segments[1].edited_text = "A different second line."                     # edited after the audio was kept
    taken = provider_audio.restore_lines(job, "azure", kedapp_render.audio_fingerprint)
    assert taken == 2 and job.segments[0].audio_stale is False
