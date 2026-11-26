"""The one thing KeDApp remembers about a dub that the order itself does not: how much care the customer asked for.

A dub is an ordinary order (service level "dub"). Its level of care (light, standard or premium) is worked out from
what the customer bought, and an editor can change it for the job in the Review panel; the choice is kept here.
"""
from __future__ import annotations

from kauli import dub_levels

from . import db

_TABLE = "CREATE TABLE IF NOT EXISTS kedapp_jobs (order_id TEXT PRIMARY KEY, review_level TEXT)"


def is_dub(order) -> bool:
    return bool(order) and order["service_level"] == "dub"


def _conn():
    conn = db.get_conn()
    conn.execute(_TABLE)
    return conn


def level_for(order) -> str:
    """The care the customer asked for: an editor's saved choice, otherwise worked out from what they bought."""
    conn = _conn()
    try:
        row = conn.execute("SELECT review_level FROM kedapp_jobs WHERE order_id = ?", (order["id"],)).fetchone()
    finally:
        conn.close()
    if row and row["review_level"]:
        return dub_levels.normalise(row["review_level"])
    addons = {k for k in ("premium_voice", "review_extra") if db.order_has_addon(order, k)}
    return dub_levels.level_for_order(order["review_tier"], addons)


def set_level(order_id: str, level: str) -> str:
    level = dub_levels.normalise(level)
    conn = _conn()
    try:
        conn.execute("INSERT INTO kedapp_jobs (order_id, review_level) VALUES (?, ?) "
                     "ON CONFLICT(order_id) DO UPDATE SET review_level = excluded.review_level", (order_id, level))
        conn.commit()
    finally:
        conn.close()
    return level
