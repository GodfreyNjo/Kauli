"""Sign-in tokens we hold for customers' other accounts (YouTube today) are kept encrypted in the database.

seal(text) encrypts with Fernet (AES-128-CBC with an HMAC-SHA256 check), and open_(text) decrypts. A value written
before this existed is still plain text: open_ returns it as it is, and migrate_youtube() seals every such row once
at start-up. The key is KAULI_TOKEN_KEY when it is set (a Fernet key kept apart from everything else, so it can live
in a secrets manager), otherwise one derived from KAULI_SESSION_SECRET with its own label. Without either (a
developer's machine) values pass through unchanged. The other integrations already seal their tokens the same way
(connections._enc). Losing or changing the key means customers reconnect; nothing else breaks.
"""
from __future__ import annotations

import base64
import hashlib
import os

PREFIX = "gAAAA"          # every Fernet token starts like this


def _fernet():
    from cryptography.fernet import Fernet
    key = os.environ.get("KAULI_TOKEN_KEY", "").strip()
    if not key:
        secret = os.environ.get("KAULI_SESSION_SECRET", "")
        if not secret:
            return None
        key = base64.urlsafe_b64encode(hashlib.sha256(f"{secret}:oauth-token-vault".encode()).digest()).decode()
    return Fernet(key.encode())


def seal(text: str | None) -> str | None:
    if not text or text.startswith(PREFIX):
        return text
    f = _fernet()
    return f.encrypt(text.encode()).decode() if f else text


def open_(text: str | None) -> str | None:
    """The plain token, or None if it can't be read (the key changed): the customer is then asked to reconnect."""
    if not text or not text.startswith(PREFIX):
        return text
    f = _fernet()
    if not f:
        return None
    try:
        return f.decrypt(text.encode()).decode()
    except Exception:  # noqa: BLE001 - an unreadable token is a reconnect, not an error page
        return None


def migrate_youtube() -> int:
    """Seal every YouTube token still stored in plain text. Returns how many rows changed. Safe at every start."""
    from . import db
    if _fernet() is None:
        return 0
    conn = db.get_conn()
    try:
        rows = conn.execute("SELECT user_id, access_token, refresh_token FROM youtube_connections").fetchall()
        plain = [r for r in rows if not all((r[c] or "").startswith(PREFIX) for c in ("access_token", "refresh_token"))]
        changed = [(seal(r["access_token"]), seal(r["refresh_token"]), r["user_id"]) for r in plain]
        conn.executemany("UPDATE youtube_connections SET access_token = ?, refresh_token = ? WHERE user_id = ?",
                         changed)
        conn.commit()
        return len(changed)
    except Exception:  # noqa: BLE001 - an old database without the table has nothing to seal
        return 0
    finally:
        conn.close()
