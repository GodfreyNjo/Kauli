"""Storage for client demos: the prospect, their short clip, the versions made of it and what they thought."""
from __future__ import annotations

import json
import secrets
import time
import uuid

from . import db

DAYS_KEPT = 30
SCHEMA = """
CREATE TABLE IF NOT EXISTS demos (
    id TEXT PRIMARY KEY,
    token TEXT UNIQUE NOT NULL,
    lead_id TEXT,
    client_name TEXT NOT NULL,
    client_email TEXT NOT NULL,
    company TEXT NOT NULL DEFAULT '',
    source_lang TEXT NOT NULL,
    target_lang TEXT NOT NULL,
    minutes_limit REAL NOT NULL DEFAULT 3,
    created_by TEXT NOT NULL,
    created_at REAL NOT NULL,
    rights_name TEXT NOT NULL DEFAULT '',
    rights_at REAL,
    rights_ip TEXT NOT NULL DEFAULT '',
    clip_path TEXT NOT NULL DEFAULT '',
    clip_name TEXT NOT NULL DEFAULT '',
    variants TEXT NOT NULL DEFAULT '[]',
    approved_variant TEXT NOT NULL DEFAULT '',
    approved_name TEXT NOT NULL DEFAULT '',
    approved_at REAL,
    quote_id TEXT,
    removed_at REAL
);
"""


def _query(sql: str, args: tuple = (), write: bool = False) -> list[dict]:
    conn = db.get_conn()
    try:
        conn.executescript(SCHEMA)                 # CREATE IF NOT EXISTS: costs nothing once it is there
        rows = [dict(r) for r in conn.execute(sql, args).fetchall()]
        if write:
            conn.commit()
        return rows
    finally:
        conn.close()


def _demo(rows: list[dict]) -> dict | None:
    if not rows:
        return None
    demo = rows[0]
    demo["variants"] = json.loads(demo["variants"])
    demo["expires_at"] = demo["created_at"] + DAYS_KEPT * 86400
    demo["expired"] = bool(demo["removed_at"]) or time.time() > demo["expires_at"]
    return demo


def create(values: dict, created_by: str) -> str:
    demo_id = uuid.uuid4().hex[:12]
    row = {**values, "id": demo_id, "token": secrets.token_urlsafe(24), "created_by": created_by,
           "created_at": time.time()}
    _query(f"INSERT INTO demos ({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})", tuple(row.values()),
           write=True)
    return demo_id


def get(demo_id: str) -> dict | None:
    return _demo(_query("SELECT * FROM demos WHERE id = ?", (demo_id,)))


def by_token(token: str) -> dict | None:
    return _demo(_query("SELECT * FROM demos WHERE token = ?", (token,)))


def everything() -> list[dict]:
    return [_demo([row]) for row in _query("SELECT * FROM demos ORDER BY created_at DESC LIMIT 200")]


def due_for_removal(now: float | None = None) -> list[dict]:
    cutoff = (now or time.time()) - DAYS_KEPT * 86400
    rows = _query("SELECT * FROM demos WHERE removed_at IS NULL AND created_at < ?", (cutoff,))
    return [_demo([row]) for row in rows]


def update(demo_id: str, values: dict) -> None:
    if "variants" in values:
        values = {**values, "variants": json.dumps(values["variants"])}
    names = ", ".join(f"{name} = ?" for name in values)
    _query(f"UPDATE demos SET {names} WHERE id = ?", (*values.values(), demo_id), write=True)
