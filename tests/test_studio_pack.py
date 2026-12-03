"""The studio pack drops into a post-production timeline, and a delivery is pushed to the client's own system."""
import hashlib
import hmac
import io
import json
import struct
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from xml.dom.minidom import parseString

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from test_kedapp import dub, env, wav_bytes, _staff  # noqa: E402,F401
from webapp import delivery_push, studio_pack  # noqa: E402


def _chunks(data: bytes) -> dict:
    found, at = {}, 12
    while at < len(data):
        name, size = data[at:at + 4], struct.unpack("<I", data[at + 4:at + 8])[0]
        found[name] = data[at + 8:at + 8 + size]
        at += 8 + size + size % 2
    return found


def test_a_broadcast_wave_is_24_bit_48k_and_stamped_with_its_start(tmp_path):
    path = tmp_path / "x.wav"
    studio_pack.write_bwf(path, np.full(481, 0.5, dtype=np.float32), 48000 * 3600, "test")
    data = path.read_bytes()
    assert data[:4] == b"RIFF" and struct.unpack("<I", data[4:8])[0] == len(data) - 8
    chunks = _chunks(data)
    channels, rate = struct.unpack("<HI", chunks[b"fmt "][2:8])
    bits = struct.unpack("<H", chunks[b"fmt "][14:16])[0]
    assert (channels, rate, bits) == (1, 48000, 24) and len(chunks[b"data"]) == 481 * 3
    low, high = struct.unpack("<II", chunks[b"bext"][338:346])
    assert low + (high << 32) == 48000 * 3600
    sample = int.from_bytes(chunks[b"data"][:3], "little", signed=True)
    assert abs(sample - 0.5 * 8388607) < 2


def test_timecode_is_checked_and_counted_in_frames():
    assert studio_pack.check_timing("25", "10:00:00:00") == ("25", "10:00:00:00")
    assert studio_pack.check_timing("12", "99:00:00:00") == ("24", "00:00:00:00")
    assert studio_pack.check_timing("24", "00:00:00:24")[1] == "00:00:00:00"                  # no 25th frame
    assert studio_pack.start_frame("25", "00:00:02:05") == 55


def test_the_pack_holds_separate_stems_a_timeline_and_checksums(env, dub):
    _staff(env)
    reply = env.client.get(f"/staff/orders/{dub['id']}/studio-pack.zip", params={"fps": "25", "tc": "10:00:00:00"})
    assert reply.status_code == 200
    with zipfile.ZipFile(io.BytesIO(reply.content)) as pack:
        names = pack.namelist()
        manifest = json.loads(pack.read("manifest.json"))
        timeline = parseString(pack.read(next(n for n in names if n.startswith("03_Timeline/"))))
        parseString(pack.read(next(n for n in names if n.endswith(".ttml"))))
        for entry in manifest["files"]:
            assert hashlib.sha256(pack.read(entry["path"])).hexdigest() == entry["sha256"], entry["path"]
        stems = [pack.read(n) for n in names if n.endswith(".wav")]
    assert any("/characters/" in n for n in names) and any("_DX_" in n for n in names)
    assert manifest["start_timecode"] == "10:00:00:00" and manifest["sample_rate"] == 48000
    assert timeline.getElementsByTagName("string")[0].firstChild.data == "10:00:00:00"
    assert len({len(_chunks(s)[b"data"]) for s in stems}) == 1                     # every file the same length
    assert env.client.get(f"/p/nothing/studio/{dub['id']}.zip").status_code == 404


def test_a_delivery_is_pushed_signed_to_the_clients_webhook(env, dub, monkeypatch):
    sent = {}
    hook = {"url": "https://hooks.example/x", "secret": "s"}
    monkeypatch.setattr(env.db, "get_client_webhook", lambda client_id: hook)
    monkeypatch.setattr(env.db, "log_webhook_delivery", lambda *a, **k: None)
    def accept(url, **kwargs):
        sent.update(kwargs, url=url)
        return SimpleNamespace(status_code=200)
    monkeypatch.setattr(delivery_push.httpx, "post", accept)
    app = SimpleNamespace(_is_safe_webhook_url=lambda url: True)
    project, quote = {"token": "tok"}, {"number": "Q-1", "title": "Series"}
    assert delivery_push.push(app, "https://k.example", project, quote, dub) is True
    body = json.loads(sent["content"])
    assert body["event"] == "project.delivered" and body["files"]["studio_pack"].endswith(f"/studio/{dub['id']}.zip")
    expected = hmac.new(b"s", f"{sent['headers']['X-Kauli-Timestamp']}.".encode() + sent["content"], hashlib.sha256)
    assert sent["headers"]["X-Kauli-Signature"] == f"sha256={expected.hexdigest()}"
    assert sent["follow_redirects"] is False
    unsafe = SimpleNamespace(_is_safe_webhook_url=lambda url: False)
    assert delivery_push.push(unsafe, "https://k.example", project, quote, dub) is False
