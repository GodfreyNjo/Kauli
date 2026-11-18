"""Helpers for the free try-it box: a browser checks a file first (/try/precheck), then sends it with the pass."""
import base64

BROWSER = {"user-agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36"}


def precheck(env, name, content, **extra):
    body = {"kind": "file", "name": name, "size": len(content), "head": base64.b64encode(content[:4096]).decode()}
    return env.client.post("/try/precheck", json={**body, **extra}, headers=BROWSER)


def link_check(env, url, headers=None):
    return env.client.post("/try/precheck", json={"kind": "link", "url": url}, headers=headers or BROWSER)


def translation_on(env):
    """The translation provider the free try needs for a translation (the suite starts with none connected)."""
    env.monkeypatch.setenv("LARA_ACCESS_KEY_ID", "id")
    env.monkeypatch.setenv("LARA_ACCESS_KEY_SECRET", "secret")


def start_try(env, wav_bytes, name="talk.wav", **data):
    """Check the file, then send it. Returns the upload's response, or the check's own when the check said no."""
    checked = precheck(env, name, wav_bytes, **data)
    if checked.status_code != 200:
        return checked
    files = {"audio": (name, wav_bytes, "audio/wav")}
    return env.client.post("/try/start", files=files, data={"source_lang": "en", **data},
                           headers={**BROWSER, "X-Try-Token": checked.json()["token"]})
