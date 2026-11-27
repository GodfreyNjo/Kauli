"""Every upload path asks for the storage link with the file's size: the server signs the link for exactly that many
bytes and refuses a request without it (409), so a path that forgets it fails for every large file."""
import re
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "webapp" / "static" / "client_wizard.js"
ASKS = re.compile(r'(?:open|send)\("POST", "/account/orders/presign-upload"')
SENDS_SIZE = re.compile(r'append\("size", String\(\w+\.size\)\)')


def test_every_call_for_a_storage_link_sends_the_files_size():
    text = SCRIPT.read_text(encoding="utf-8")
    calls = [m.start() for m in ASKS.finditer(text)]
    assert len(calls) == 2, "the single-file and the multi-file upload each ask for a storage link"
    for at in calls:
        assert SENDS_SIZE.search(text[max(0, at - 900):at]), "this call does not send the file's size"
