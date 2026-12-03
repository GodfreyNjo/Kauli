"""Storage for dubbing inquiries, quotes and company accounts. The tables are made the first time they are used."""
from __future__ import annotations

import json
import secrets
import time
import uuid

from . import db

SCHEMA = """
-- What was asked for on the dubbing quote form, kept beside the lead it made.
CREATE TABLE IF NOT EXISTS dubbing_inquiries (
    lead_id TEXT NOT NULL,
    details TEXT NOT NULL,
    created_at REAL NOT NULL
);

-- A priced offer to a client; token is the private link the client opens.
CREATE TABLE IF NOT EXISTS quotes (
    id TEXT PRIMARY KEY,
    number TEXT NOT NULL,
    token TEXT UNIQUE NOT NULL,
    lead_id TEXT,
    company_id TEXT,
    client_name TEXT NOT NULL,
    client_email TEXT NOT NULL,
    company TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    lines TEXT NOT NULL DEFAULT '[]',
    setup_fee REAL NOT NULL DEFAULT 0,
    rush INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    terms TEXT NOT NULL DEFAULT '',
    valid_days INTEGER NOT NULL DEFAULT 30,
    status TEXT NOT NULL DEFAULT 'draft',       -- draft | sent | accepted | declined
    created_by TEXT,
    created_at REAL NOT NULL,
    sent_at REAL,
    decided_at REAL,
    decided_name TEXT,
    doc_details TEXT NOT NULL DEFAULT '{}'      -- what staff filled in for the project's documents
);

-- A business client: who they are, who looks after them and what was agreed.
CREATE TABLE IF NOT EXISTS companies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    contact_name TEXT NOT NULL DEFAULT '',
    contact_email TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT '',
    account_owner TEXT NOT NULL DEFAULT '',
    billing_terms TEXT NOT NULL DEFAULT '',
    rates TEXT NOT NULL DEFAULT '{}',
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'prospect',
    lead_id TEXT,
    created_at REAL NOT NULL
);
"""


def _conn():
    conn = db.get_conn()
    conn.executescript(SCHEMA)                    # CREATE IF NOT EXISTS: costs nothing once they are there
    return conn


def _rows(sql: str, args: tuple = ()) -> list[dict]:
    conn = _conn()
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def _one(sql: str, args: tuple = ()) -> dict | None:
    found = _rows(sql, args)
    return found[0] if found else None


def _run(sql: str, args: tuple = ()) -> None:
    conn = _conn()
    try:
        conn.execute(sql, args)
        conn.commit()
    finally:
        conn.close()


def _insert(table: str, values: dict) -> None:
    names = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    _run(f"INSERT INTO {table} ({names}) VALUES ({marks})", tuple(values.values()))


def _update(table: str, row_id: str, values: dict) -> None:
    names = ", ".join(f"{name} = ?" for name in values)
    _run(f"UPDATE {table} SET {names} WHERE id = ?", (*values.values(), row_id))


# ------------------------------------------------------------------------------------------------ inquiries
def save_inquiry(lead_id: str, details: dict) -> None:
    _insert("dubbing_inquiries", {"lead_id": lead_id, "details": json.dumps(details), "created_at": time.time()})


def inquiry_for(lead_id: str) -> dict | None:
    row = _one("SELECT details FROM dubbing_inquiries WHERE lead_id = ? ORDER BY created_at DESC", (lead_id,))
    return json.loads(row["details"]) if row else None


# ------------------------------------------------------------------------------------------------ quotes
def _quote(row: dict | None) -> dict | None:
    if row:
        row["lines"] = json.loads(row["lines"] or "[]")
        row["doc_details"] = json.loads(row.get("doc_details") or "{}")
    return row


def create_quote(values: dict, created_by: str) -> str:
    quote_id = uuid.uuid4().hex[:12]
    number = f"Q-{time.strftime('%Y%m%d')}-{quote_id[:4].upper()}"
    _insert("quotes", {**values, "lines": json.dumps(values["lines"]), "id": quote_id, "number": number,
                       "token": secrets.token_urlsafe(24), "status": "draft", "created_by": created_by,
                       "created_at": time.time()})
    return quote_id


def update_quote(quote_id: str, values: dict) -> None:
    for name in ("lines", "doc_details"):
        if name in values:
            values = {**values, name: json.dumps(values[name])}
    _update("quotes", quote_id, values)


def get_quote(quote_id: str) -> dict | None:
    return _quote(_one("SELECT * FROM quotes WHERE id = ?", (quote_id,)))


def quote_by_token(token: str) -> dict | None:
    return _quote(_one("SELECT * FROM quotes WHERE token = ?", (token,)))


def list_quotes(company_id: str | None = None) -> list[dict]:
    where, args = ("WHERE company_id = ?", (company_id,)) if company_id else ("", ())
    return [_quote(r) for r in _rows(f"SELECT * FROM quotes {where} ORDER BY created_at DESC LIMIT 300", args)]


def expires_at(quote: dict) -> float | None:
    return quote["sent_at"] + quote["valid_days"] * 86400 if quote.get("sent_at") else None


def is_open(quote: dict) -> bool:
    """Sent, not yet answered and not out of date."""
    end = expires_at(quote)
    return quote["status"] == "sent" and (end is None or time.time() < end)


# ------------------------------------------------------------------------------------------------ companies
def _company(row: dict | None) -> dict | None:
    if row:
        row["rates"] = json.loads(row["rates"] or "{}")
    return row


def create_company(values: dict) -> str:
    company_id = uuid.uuid4().hex[:12]
    _insert("companies", {**values, "rates": json.dumps(values.get("rates") or {}), "id": company_id,
                          "created_at": time.time()})
    return company_id


def update_company(company_id: str, values: dict) -> None:
    if "rates" in values:
        values = {**values, "rates": json.dumps(values["rates"])}
    _update("companies", company_id, values)


def get_company(company_id: str) -> dict | None:
    return _company(_one("SELECT * FROM companies WHERE id = ?", (company_id,)))


def list_companies() -> list[dict]:
    return [_company(r) for r in _rows("SELECT * FROM companies ORDER BY name COLLATE NOCASE")]


def company_orders(email: str) -> list[dict]:
    """The orders of the account that signed up with the company's contact address, newest first."""
    return _rows("SELECT o.id, o.original_filename, o.status, o.service_level, o.duration_minutes, o.created_at "
                 "FROM orders o JOIN users u ON u.id = o.client_id WHERE lower(u.email) = lower(?) "
                 "ORDER BY o.created_at DESC LIMIT 50", (email,))
