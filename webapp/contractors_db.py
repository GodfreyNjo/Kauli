"""Storage for independent contractors: what each offers, the agreement they signed and the work assigned to them.

The people themselves are the voice_actors roster (name, email, languages, rate, and the login linked to it); these
tables, made the first time they are used, hold the rest.
"""
from __future__ import annotations

import json
import time
import uuid

from . import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS contractor_services (
    actor_id TEXT PRIMARY KEY,
    services TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS contractor_agreements (
    actor_id TEXT NOT NULL,
    version TEXT NOT NULL,
    signed_name TEXT NOT NULL,
    signed_at REAL NOT NULL,
    ip TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS contractor_assignments (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    role TEXT NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    rate_per_min REAL NOT NULL DEFAULT 0,
    bonus_per_min REAL NOT NULL DEFAULT 0,     -- extra for rush or difficult work
    rate_basis TEXT NOT NULL DEFAULT '',       -- why this rate, as the pay model put it
    minutes REAL NOT NULL DEFAULT 0,
    due TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'assigned',   -- assigned | submitted | approved | paid | cancelled
    created_by TEXT,
    created_at REAL NOT NULL,
    submitted_at REAL,
    approved_at REAL,
    paid_at REAL,
    paid_reference TEXT NOT NULL DEFAULT '',
    pay_run TEXT NOT NULL DEFAULT '',
    tax_rate REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS contractor_payout_details (
    actor_id TEXT PRIMARY KEY,
    details TEXT NOT NULL DEFAULT '{}'
);
"""


def _query(sql: str, args: tuple = (), write: bool = False) -> list[dict]:
    conn = db.get_conn()
    try:
        conn.executescript(SCHEMA)                 # CREATE IF NOT EXISTS: costs nothing once they are there
        rows = conn.execute(sql, args).fetchall()
        if write:
            conn.commit()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def services(actor_id: str) -> list[str]:
    rows = _query("SELECT services FROM contractor_services WHERE actor_id = ?", (actor_id,))
    return json.loads(rows[0]["services"]) if rows else []


def set_services(actor_id: str, chosen: list[str]) -> None:
    _query("INSERT INTO contractor_services (actor_id, services) VALUES (?, ?) "
           "ON CONFLICT(actor_id) DO UPDATE SET services = excluded.services",
           (actor_id, json.dumps(chosen)), write=True)


def agreement(actor_id: str, version: str) -> dict | None:
    rows = _query("SELECT * FROM contractor_agreements WHERE actor_id = ? AND version = ?", (actor_id, version))
    return rows[0] if rows else None


def sign(actor_id: str, version: str, name: str, ip: str) -> None:
    if not agreement(actor_id, version):
        _query("INSERT INTO contractor_agreements (actor_id, version, signed_name, signed_at, ip) "
               "VALUES (?, ?, ?, ?, ?)", (actor_id, version, name, time.time(), ip), write=True)


def assign(actor_id: str, order_id: str, role: str, values: dict, created_by: str) -> str:
    assignment_id = uuid.uuid4().hex[:12]
    _query("INSERT INTO contractor_assignments (id, actor_id, order_id, role, instructions, rate_per_min, "
           "bonus_per_min, minutes, due, created_by, created_at, rate_basis) "
           "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
           (assignment_id, actor_id, order_id, role, values["instructions"], values["rate_per_min"],
            values["bonus_per_min"], values["minutes"], values["due"], created_by, time.time(),
            values.get("rate_basis", "")), write=True)
    return assignment_id


def assignment(assignment_id: str) -> dict | None:
    rows = _query("SELECT * FROM contractor_assignments WHERE id = ?", (assignment_id,))
    return rows[0] if rows else None


def assignments(actor_id: str) -> list[dict]:
    return _query("SELECT a.*, o.original_filename, o.source_lang, o.target_lang, o.status AS order_status "
                  "FROM contractor_assignments a LEFT JOIN orders o ON o.id = a.order_id "
                  "WHERE a.actor_id = ? ORDER BY a.created_at DESC LIMIT 200", (actor_id,))


def set_status(assignment_id: str, status: str) -> None:
    stamp = {"submitted": "submitted_at", "approved": "approved_at"}.get(status)
    extra = f", {stamp} = ?" if stamp else ""
    args = [status, time.time()] if stamp else [status]
    _query(f"UPDATE contractor_assignments SET status = ?{extra} WHERE id = ?", (*args, assignment_id), write=True)


def payable() -> list[dict]:
    """Approved work not yet paid."""
    return _query("SELECT * FROM contractor_assignments WHERE status = 'approved' ORDER BY approved_at")


def mark_paid(ids: list[str], run: str, reference: str, tax_rate: float) -> None:
    for assignment_id in ids:
        _query("UPDATE contractor_assignments SET status = 'paid', paid_at = ?, pay_run = ?, paid_reference = ?, "
               "tax_rate = ? WHERE id = ? AND status = 'approved'",
               (time.time(), run, reference, tax_rate, assignment_id), write=True)


def pay_runs() -> list[dict]:
    return _query("SELECT a.pay_run AS run, a.actor_id, COALESCE(v.name, 'Removed') AS name, "
                  "SUM((a.rate_per_min + a.bonus_per_min) * a.minutes) AS gross FROM contractor_assignments a "
                  "LEFT JOIN voice_actors v ON v.id = a.actor_id WHERE a.status = 'paid' "
                  "GROUP BY a.pay_run, a.actor_id ORDER BY a.pay_run DESC LIMIT 100")


def paid_in(run: str, actor_id: str) -> list[dict]:
    return _query("SELECT a.*, o.original_filename FROM contractor_assignments a "
                  "LEFT JOIN orders o ON o.id = a.order_id WHERE a.pay_run = ? AND a.actor_id = ? "
                  "AND a.status = 'paid' ORDER BY a.approved_at", (run, actor_id))


def payout_details(actor_id: str) -> dict:
    rows = _query("SELECT details FROM contractor_payout_details WHERE actor_id = ?", (actor_id,))
    return json.loads(rows[0]["details"]) if rows else {}


def set_payout_details(actor_id: str, details: dict) -> None:
    _query("INSERT INTO contractor_payout_details (actor_id, details) VALUES (?, ?) "
           "ON CONFLICT(actor_id) DO UPDATE SET details = excluded.details",
           (actor_id, json.dumps(details)), write=True)


def open_assignment(actor_id: str, order_id: str, role: str) -> dict | None:
    rows = _query("SELECT * FROM contractor_assignments WHERE actor_id = ? AND order_id = ? AND role = ? "
                  "AND status = 'assigned'", (actor_id, order_id, role))
    return rows[0] if rows else None


def assignable_orders() -> list[dict]:
    """Jobs work can be given on: recent orders that are not finished."""
    return _query("SELECT id, original_filename, source_lang, target_lang, duration_minutes, status, service_level "
                  "FROM orders WHERE status IN ('processing', 'queued', 'awaiting_review', 'editor_returned') "
                  "ORDER BY created_at DESC LIMIT 100")
