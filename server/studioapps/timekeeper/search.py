"""
Timekeeper ·
server/studioapps/timekeeper/search.py

Finding things in Timekeeper: bookings by customer or what was booked, booking types (services)
by name, customers by name, email or phone. StudioHub's search everywhere asks through
`/_studio/.../search` (contract 2, design §7.4); the bookings and customers screens' search
boxes use the same matches (BOOKING_MATCH, CUSTOMER_MATCH). As on those screens, an owner finds
everyone's; a team member their own bookings, types and customers.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .bookings import LIST_SQL

BOOKING_MATCH = "(c.name LIKE ? OR c.email LIKE ? OR b.title LIKE ?)"
CUSTOMER_MATCH = "(c.name LIKE ? OR c.email LIKE ? OR c.phone LIKE ?)"
STATUS = {"pending": "waiting for approval", "confirmed": "confirmed", "cancelled": "cancelled",
          "declined": "declined", "no_show": "no-show"}  # fmt: skip


def pattern(q: str) -> list[str]:
    """The three LIKE values for BOOKING_MATCH or CUSTOMER_MATCH."""
    return [f"%{q.strip()}%"] * 3


def _when(start_utc: str, zone: str) -> str:
    try:
        moment = datetime.fromisoformat(start_utc.replace("Z", "+00:00")).astimezone(ZoneInfo(zone or "UTC"))
    except (ValueError, ZoneInfoNotFoundError):
        return start_utc[:16].replace("T", " ")
    return f"{moment:%a} {moment.day} {moment:%b}, {moment.hour % 12 or 12}:{moment:%M} {moment:%p}"


def _joined(*parts: object) -> str:
    return " · ".join(str(p) for p in parts if p)


def find(conn: sqlite3.Connection, q: str, user_id: str | None, limit: int = 8) -> list[dict[str, Any]]:
    """Bookings (nearest in time first), types, then customers. `user_id` None: an owner's view."""
    if not q.strip():
        return []
    found: list[dict[str, Any]] = []
    mine, args = ("", []) if user_id is None else (" AND b.user_id = ?", [user_id])
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    for row in conn.execute(
        LIST_SQL + f" WHERE {BOOKING_MATCH}{mine} ORDER BY ABS(julianday(b.start_utc) - julianday(?)) LIMIT ?",
        [*pattern(q), *args, now, limit],
    ).fetchall():
        who = row["user_name"] if user_id is None else ""
        status = STATUS.get(row["status"], row["status"])
        found.append(
            {"type": "booking", "title": f"{row['title']} with {row['customer_name']}",
             "subtitle": _joined(_when(row["start_utc"], row["user_tz"]), status, who),
             "link": f"/bookings/{row['id']}"}
        )  # fmt: skip
    own, args = ("", []) if user_id is None else (" AND t.user_id = ?", [user_id])
    for row in conn.execute(
        "SELECT t.id, t.name, t.active, u.name AS user_name FROM booking_types t JOIN users u ON u.id = t.user_id"
        f" WHERE t.name LIKE ?{own} ORDER BY t.name LIMIT ?",
        [f"%{q.strip()}%", *args, limit],
    ).fetchall():
        found.append(
            {"type": "service", "title": row["name"],
             "subtitle": _joined(row["user_name"] if user_id is None else "", "" if row["active"] else "turned off"),
             "link": f"/types/{row['id']}"}
        )  # fmt: skip
    seen, args = ("", []) if user_id is None else (
        " AND c.id IN (SELECT customer_id FROM bookings WHERE user_id = ?)", [user_id])  # fmt: skip
    for row in conn.execute(
        f"SELECT c.id, c.name, c.email, c.phone FROM customers c WHERE {CUSTOMER_MATCH}{seen}"
        " ORDER BY c.name COLLATE NOCASE LIMIT ?",
        [*pattern(q), *args, limit],
    ).fetchall():
        found.append(
            {"type": "customer", "title": row["name"], "subtitle": _joined(row["email"], row["phone"]),
             "link": f"/customers/{row['id']}"}
        )  # fmt: skip
    return found[:limit]
