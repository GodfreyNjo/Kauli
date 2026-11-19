"""Direct-to-storage client uploads via Cloudflare R2, presigned URLs.

Real problem this fixes: every client upload used to go client -> Cloudflare
Tunnel -> this app -> local disk. Cloudflare's own documented limit for a
Tunnel-proxied hostname on the Free/Pro plan is 100MB per request body -
above that, the upload doesn't cleanly error, it can just hang. Confirmed
live: a real client's larger file stalled forever with zero trace of the
request ever reaching this app's own logs - it never got past Cloudflare's
edge at all.

The fix: the client's browser uploads straight to R2 using a short-lived
presigned URL this app hands out (see generate_presigned_put) - that PUT
never touches the Tunnel or this app's request-handling at all, so the
100MB proxy cap simply doesn't apply. This app then downloads the object
from R2 to local disk (download_object) and runs the EXACT SAME real
security validation (upload_security.validate_media_upload) it always
has, via a tiny adapter (see app.py's _LocalFileAdapter) - never a
second, parallel copy of that logic for the R2 path.

Uses the SAME R2 bucket/credentials already set up for nightly backups
(see the launch runway's backup automation) - client uploads live under
a client-uploads/ prefix, deleted once safely landed on local disk. This
is deliberately transient staging, not permanent storage; the real,
permanent copy is the local file (itself backed up nightly under a
different prefix), matching how every other order file already works.
"""
from __future__ import annotations

import os
import re
import time
import uuid
from pathlib import Path

R2_BUCKET = os.environ.get("R2_BUCKET", "kauli-backups")
_UPLOAD_PREFIX = "client-uploads"


def r2_configured() -> bool:
    return bool(
        os.environ.get("R2_ACCOUNT_ID")
        and os.environ.get("R2_ACCESS_KEY_ID")
        and os.environ.get("R2_SECRET_ACCESS_KEY")
    )


def _client():
    import boto3
    account_id = os.environ["R2_ACCOUNT_ID"]
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )


_names: dict[str, tuple[str, float, str]] = {}  # key -> (the customer's file name, when, whose upload it is)
# Only keys this module hands out are ever read or deleted: the bucket also holds the nightly backups, and the key
# comes back from the browser. (The second form is the older key, which carried the file name.)
_KEY_RE = re.compile(r"^client-uploads/[0-9a-f]{32}(?:\.[a-z0-9]{1,6}|/[^/\\]{1,150})?$")


def is_upload_key(key: str) -> bool:
    return bool(_KEY_RE.match(key or "")) and ".." not in (key or "")


def new_upload_key(original_filename: str, owner: str = "") -> str:
    """A random, non-guessable object key: a fresh id and the extension only. The customer's own file name never
    reaches the storage (it is kept here, then in the order row, for display), so a key can't be guessed, can't
    collide, and can't carry a path or a script name."""
    ext = Path(original_filename or "").suffix.lower()
    ext = ext if ext.isascii() and ext[1:].isalnum() and len(ext) <= 6 else ""
    key = f"{_UPLOAD_PREFIX}/{uuid.uuid4().hex}{ext}"
    now = time.time()
    for old in [k for k, (_, at, _o) in _names.items() if now - at > 3600]:
        _names.pop(old, None)
    _names[key] = (Path(original_filename or "").name[-150:], now, owner)
    return key


def name_for(key: str) -> str:
    """The file name the customer chose for this upload (only for showing it), or "Recording.<ext>" when it is
    no longer known (the app restarted between the upload and the order)."""
    kept = _names.pop(key, None)
    return kept[0] if kept and kept[0] else "Recording" + Path(key).suffix


def generate_presigned_put(key: str, content_type: str, size: int, expires_s: int = 900) -> str | None:
    """A 15-minute write-only URL for exactly one object key and exactly `size` bytes. The size is part of the
    signature, so storage refuses a bigger (or any other) body: checked live, the right size is stored and
    double the size gets 403. The URL grants nothing else and expires whether or not it is used."""
    if not r2_configured():
        return None
    try:
        return _client().generate_presigned_url(
            "put_object",
            Params={"Bucket": R2_BUCKET, "Key": key, "ContentType": content_type or "application/octet-stream",
                    "ContentLength": int(size)},
            ExpiresIn=expires_s,
        )
    except Exception:
        return None


def belongs_to(key: str, owner: str) -> bool:
    """An upload key may be used only by the account it was made for. A key this process no longer remembers (the
    app restarted) is allowed if it has the upload form: it is random, so only the person who uploaded knows it."""
    if not is_upload_key(key):
        return False
    kept = _names.get(key)
    return kept is None or not kept[2] or not owner or kept[2] == owner


def download_object(key: str, dest_path: Path) -> bool:
    """Pulls a just-uploaded object down to local disk so the real
    validation/processing pipeline (which needs a real local file path -
    ffmpeg, faster-whisper, etc.) can run exactly as it always has."""
    if not r2_configured() or not is_upload_key(key):
        return False
    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        _client().download_file(R2_BUCKET, key, str(dest_path))
        return True
    except Exception:
        return False


def delete_object(key: str) -> None:
    """Best-effort cleanup of the transient staging copy once it's safely
    landed on local disk - never raises, since a leftover staged object
    is a minor storage-cost annoyance, not a correctness problem, and
    shouldn't fail an otherwise-successful order submission."""
    if not r2_configured() or not is_upload_key(key):
        return
    try:
        _client().delete_object(Bucket=R2_BUCKET, Key=key)
    except Exception:
        pass


def head_object_size(key: str, owner: str = "") -> int | None:
    """Real size of what actually landed in R2, checked server-side
    before ever downloading it - the client's own reported size (used to
    pick the content-type/validate up front) is not trusted on its own,
    same "never trust the client" principle upload_security.py already
    applies to a direct multipart upload."""
    if not r2_configured() or not belongs_to(key, owner):
        return None
    try:
        resp = _client().head_object(Bucket=R2_BUCKET, Key=key)
        return resp.get("ContentLength")
    except Exception:
        return None
