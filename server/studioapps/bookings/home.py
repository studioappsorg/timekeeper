"""
Bookings ·
server/studioapps/bookings/home.py

What StudioHub's Home shows from Bookings (StudioHub design §7, contract 2): figures for an
account, and bookings waiting for someone's approval. "Today" is the business's day, in its
time zone. Owners see every team member's bookings; a team member sees their own.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import store

STATS: list[dict[str, Any]] = [
    {"id": "bookings_today", "label": "Bookings today", "format": "number", "link": "/bookings"},
    {"id": "bookings_week", "label": "Bookings this week", "format": "number", "link": "/bookings"},
    {"id": "waiting", "label": "Waiting for approval", "format": "number", "link": "/bookings"},
]

LIVE = "('pending', 'confirmed')"


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _zone(conn: sqlite3.Connection) -> ZoneInfo:
    try:
        return ZoneInfo(str(store.organisation(conn)["time_zone"] or "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def stats(conn: sqlite3.Connection, at: datetime | None = None) -> dict[str, int]:
    local = (at or datetime.now(UTC)).astimezone(_zone(conn))
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=(day.isoweekday() - int(store.organisation(conn)["week_starts"] or 1)) % 7)

    def count(start: datetime, end: datetime) -> int:
        return int(
            conn.execute(
                f"SELECT COUNT(*) FROM bookings WHERE status IN {LIVE} AND start_utc >= ? AND start_utc < ?",
                (_utc(start), _utc(end)),
            ).fetchone()[0]
        )

    return {
        "bookings_today": count(day, day + timedelta(days=1)),
        "bookings_week": count(week, week + timedelta(days=7)),
        "waiting": int(conn.execute("SELECT COUNT(*) FROM bookings WHERE status = 'pending'").fetchone()[0]),
    }


def attention(conn: sqlite3.Connection, user_id: str | None, role: str, base_path: str = "") -> list[dict[str, Any]]:
    """Bookings waiting for approval: an owner's are everyone's, a team member's their own."""
    if role != "owner" and user_id is None:
        return []
    sql = "SELECT id, title, start_utc FROM bookings WHERE status = 'pending'"
    args: tuple[Any, ...] = ()
    if role != "owner":
        sql += " AND user_id = ?"
        args = (user_id,)
    rows = conn.execute(sql + " ORDER BY start_utc", args).fetchall()
    items = _groups_attention(conn, user_id if role != "owner" else None, role, base_path)
    if not rows:
        return items
    n = len(rows)
    one = rows[0]["id"] if n == 1 else None
    return [
        *items,
        {
            "key": "waiting-for-approval",
            "text": f"{n} booking{'s' if n != 1 else ''} waiting for approval",
            "count": n,
            "level": "urgent" if n and rows[0]["start_utc"] < _utc(datetime.now(UTC) + timedelta(days=1)) else "normal",
            "link": f"{base_path}/bookings/{one}" if one else f"{base_path}/bookings",
        },
    ]


def _groups_attention(conn: sqlite3.Connection, user_id: str | None, role: str, base_path: str) -> list[dict[str, Any]]:
    """Group sessions in the next two weeks whose teacher is away, and timetable dates that
    couldn't be made (owners)."""
    from . import timetable

    out: list[dict[str, Any]] = []
    cover = [s for s in timetable.needing_cover(conn) if user_id is None or s["user_id"] == user_id]
    if cover:
        n = len(cover)
        out.append(
            {
                "key": "needs-cover",
                "text": f"{n} session{'s' if n != 1 else ''} need{'s' if n == 1 else ''} cover",
                "count": n,
                "level": "urgent" if cover[0]["start_utc"] < _utc(datetime.now(UTC) + timedelta(days=2)) else "normal",
                "link": f"{base_path}/sessions/{cover[0]['id']}",
            }
        )
    if role == "owner":
        skipped = len(timetable.listing(conn)["skipped"])
        if skipped:
            out.append(
                {
                    "key": "timetable-skipped",
                    "text": f"{skipped} timetable session{'s' if skipped != 1 else ''} couldn't be made",
                    "count": skipped,
                    "level": "normal",
                    "link": f"{base_path}/availability/timetable",
                }
            )
    return out
