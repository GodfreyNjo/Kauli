"""Storage for client projects: one for each accepted quote, with what has happened and when."""
from __future__ import annotations

import json
import secrets
import time
import uuid

from . import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    token TEXT UNIQUE NOT NULL,
    quote_id TEXT UNIQUE NOT NULL,
    created_at REAL NOT NULL,
    agreement_name TEXT NOT NULL DEFAULT '',
    agreement_at REAL,
    agreement_ip TEXT NOT NULL DEFAULT '',
    deposit_at REAL,
    deposit_ref TEXT NOT NULL DEFAULT '',
    materials_at REAL,
    materials_note TEXT NOT NULL DEFAULT '',
    order_ids TEXT NOT NULL DEFAULT '[]',
    frame_rate TEXT NOT NULL DEFAULT '24',          -- of the client's picture, for the studio pack
    tc_start TEXT NOT NULL DEFAULT '00:00:00:00',
    delivered_at REAL,
    changes TEXT NOT NULL DEFAULT '[]',
    accepted_at REAL,
    accepted_name TEXT NOT NULL DEFAULT '',
    final_at REAL,
    final_ref TEXT NOT NULL DEFAULT '',
    rating INTEGER,
    feedback TEXT NOT NULL DEFAULT '',
    may_quote INTEGER NOT NULL DEFAULT 0,
    feedback_at REAL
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


def _project(rows: list[dict]) -> dict | None:
    if not rows:
        return None
    project = rows[0]
    project["order_ids"] = json.loads(project["order_ids"])
    project["changes"] = json.loads(project["changes"])
    return project


def create(quote_id: str) -> dict:
    """The project of a quote, made once."""
    found = by_quote(quote_id)
    if found:
        return found
    _query("INSERT OR IGNORE INTO projects (id, token, quote_id, created_at) VALUES (?, ?, ?, ?)",
           (uuid.uuid4().hex[:12], secrets.token_urlsafe(24), quote_id, time.time()), write=True)
    return by_quote(quote_id)


def by_quote(quote_id: str) -> dict | None:
    return _project(_query("SELECT * FROM projects WHERE quote_id = ?", (quote_id,)))


def get(project_id: str) -> dict | None:
    return _project(_query("SELECT * FROM projects WHERE id = ?", (project_id,)))


def by_token(token: str) -> dict | None:
    return _project(_query("SELECT * FROM projects WHERE token = ?", (token,)))


def everything() -> list[dict]:
    return [_project([row]) for row in _query("SELECT * FROM projects ORDER BY created_at DESC LIMIT 300")]


def update(project_id: str, values: dict) -> None:
    for name in ("order_ids", "changes"):
        if name in values:
            values = {**values, name: json.dumps(values[name])}
    names = ", ".join(f"{name} = ?" for name in values)
    _query(f"UPDATE projects SET {names} WHERE id = ?", (*values.values(), project_id), write=True)


def record_once(project_id: str, column: str, values: dict) -> bool:
    """Set `values` only if `column` is still empty (a payment or signature is recorded once). True when it was."""
    if column not in ("agreement_at", "deposit_at", "final_at", "accepted_at", "feedback_at"):
        raise ValueError(column)
    names = ", ".join(f"{name} = ?" for name in values)
    conn = db.get_conn()
    try:
        conn.executescript(SCHEMA)
        done = conn.execute(f"UPDATE projects SET {names} WHERE id = ? AND {column} IS NULL",
                            (*values.values(), project_id)).rowcount
        conn.commit()
        return bool(done)
    finally:
        conn.close()
