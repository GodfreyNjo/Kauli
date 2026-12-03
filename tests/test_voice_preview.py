"""A voice can be heard before it is applied, refined, and cloned only with the customer's consent."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from kauli.models import Job  # noqa: E402
from test_kedapp import dub, env, wav_bytes, _api, _staff, _state  # noqa: E402,F401
from webapp import kedapp_preview, kedapp_voices  # noqa: E402


def _manifest(order):
    return Job.load(str(Path(order["outdir"]) / "manifest.json"))


def test_only_known_refinements_in_range_are_kept():
    assert kedapp_voices.clean_tuning({"stability": "0.8", "speed": 9, "style": 0.0, "bogus": 1}) == {"stability": 0.8,
                                                                                                    "speed": 1.2}
    assert kedapp_voices.clean_tuning({"stability": "x"}) == {} and kedapp_voices.clean_tuning(None) == {}


def test_a_ready_made_voice_is_heard_from_its_published_sample_and_nothing_changes(env, dub, monkeypatch):
    _staff(env)
    monkeypatch.setattr(kedapp_preview, "_stock", lambda voice_id: b"ID3sample")
    before = _manifest(dub).speaker_voice_names
    reply = env.client.get(f"/staff/kedapp/{dub['id']}/api/voice-preview",
                           params={"speaker": "A", "kind": "elevenlabs", "key": "voiceAAAAAAAA1"})
    assert reply.status_code == 200 and reply.content == b"ID3sample" and reply.headers["content-type"] == "audio/mpeg"
    assert _manifest(dub).speaker_voice_names == before
    other = env.client.get(f"/staff/kedapp/{dub['id']}/api/voice-preview", headers={"sec-fetch-site": "cross-site"},
                           params={"speaker": "A", "kind": "elevenlabs", "key": "voiceAAAAAAAA1"})
    assert other.status_code == 403
    bad = env.client.get(f"/staff/kedapp/{dub['id']}/api/voice-preview",
                         params={"speaker": "A", "kind": "piper", "key": "no-such-voice"})
    assert bad.status_code == 400


def test_a_refinement_is_kept_and_the_speakers_lines_are_to_be_voiced_again(env, dub):
    _staff(env)
    done = _api(env, dub, "speaker/A/tune", {"stability": 0.8, "speed": 0.9}).json()
    assert done["ok"] and _manifest(dub).speaker_voice_tuning == {"A": {"stability": 0.8, "speed": 0.9}}
    assert all(s.audio_stale for s in _manifest(dub).segments if s.speaker_id == "A" and s.segment_type != "gap")
    _api(env, dub, "speaker/A/tune", {"stability": 0.5, "speed": 1.0})
    assert _manifest(dub).speaker_voice_tuning == {}


def test_without_consent_the_editor_can_only_ask_the_customer(env, dub):
    _staff(env)
    refused = _api(env, dub, "speaker/A/clone")
    assert refused.status_code == 400 and "consent" in refused.json()["error"]
    assert _api(env, dub, "ask-clone-consent").json()["ok"]
    messages = env.db.list_messages(dub["id"], include_internal=False)
    assert any("allow voice cloning" in m["body"] for m in messages)
    assert not env.db.get_order(dub["id"])["voice_clone_consent_given_at"]          # asking is not consent
    assert _state(env, dub)["speakers"]
