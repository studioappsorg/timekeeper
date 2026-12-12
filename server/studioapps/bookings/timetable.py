"""
Bookings ·
server/studioapps/bookings/timetable.py

The timetable: weekly patterns that sessions are made from ("Vinyasa, Mondays 6:00 am, Alex,
Main studio"). Times are wall-clock in the business's time zone, so 6:00 am stays 6:00 am
across daylight saving changes.

Sessions are made ahead, not worked out on the fly: `fill` makes each row's sessions up to its
group's booking window, one per date, and the worker calls it every so often. Each is a real
session, so cover, moving one week or cancelling one week edits that session alone.

Changing a row asks what to do with sessions already made: `future` remakes the ones nobody has
booked and that haven't been changed by hand, and lists the booked ones for the team to check;
`new` leaves them all and changes only sessions still to be made.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
import time as clock
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from . import audit, sessions, store
from .db import now, transaction, utc_text
from .errors import ProblemError, not_found
from .ids import new_id

Apply = Literal["future", "new"]


def zone(conn: sqlite3.Connection) -> ZoneInfo:
    return ZoneInfo(store.organisation(conn)["time_zone"] or "UTC")


def local_start(day: date, start_min: int, where: ZoneInfo) -> datetime:
    return datetime.combine(day, time(start_min // 60, start_min % 60), where).astimezone(UTC)


def get(conn: sqlite3.Connection, row_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM timetable WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise not_found("Timetable entry", row_id)
    found: sqlite3.Row = row
    return found


# --------------------------------------------------------------------------- making sessions


def fill(conn: sqlite3.Connection, *, moment: datetime | None = None, only: str | None = None) -> dict[str, int]:
    """Make the sessions still missing, up to each group's booking window. A date that can't be
    made (the person or room is already booked, the person is switched off) is noted once in
    `timetable_skips` and not tried again until the row changes or the skip is cleared."""
    moment = moment or datetime.now(UTC)
    where = zone(conn)
    today = moment.astimezone(where).date()
    made = skipped = 0
    rows = conn.execute(
        "SELECT r.*, t.max_days_ahead, t.active AS type_active, t.kind FROM timetable r"
        " JOIN booking_types t ON t.id = r.type_id"
        " WHERE (r.ends_on IS NULL OR r.ends_on >= ?) AND (? IS NULL OR r.id = ?)",
        (today.isoformat(), only, only),
    ).fetchall()
    for row in rows:
        if not row["type_active"] or row["kind"] != "group":
            continue
        first = max(today, date.fromisoformat(row["starts_on"]))
        last = today + timedelta(days=row["max_days_ahead"])
        if row["ends_on"]:
            last = min(last, date.fromisoformat(row["ends_on"]))
        have = {
            r["occurs_on"]
            for r in conn.execute(
                "SELECT occurs_on FROM group_sessions WHERE timetable_id = ? AND occurs_on >= ?",
                (row["id"], first.isoformat()),
            )
        } | {
            r["occurs_on"]
            for r in conn.execute("SELECT occurs_on FROM timetable_skips WHERE timetable_id = ?", (row["id"],))
        }
        day = first + timedelta(days=(row["weekday"] - first.isoweekday()) % 7)
        while day <= last:
            start = local_start(day, row["start_min"], where)
            if day.isoformat() not in have and start > moment:
                try:
                    sessions.create(
                        conn,
                        sessions.NewSession(
                            type_id=row["type_id"],
                            start=start,
                            user_id=row["user_id"],
                            room_id=row["room_id"],
                            capacity=row["capacity"],
                            actor="timetable",
                            timetable_id=row["id"],
                            occurs_on=day.isoformat(),
                        ),
                    )
                    made += 1
                except ProblemError as problem:
                    with transaction(conn):
                        conn.execute(
                            "INSERT OR IGNORE INTO timetable_skips (timetable_id, occurs_on, reason, created_at)"
                            " VALUES (?, ?, ?, ?)",
                            (row["id"], day.isoformat(), problem.title, now()),
                        )
                    skipped += 1
            day += timedelta(days=7)
    return {"made": made, "skipped": skipped}


_last_filled: dict[str, float] = {}
FILL_EVERY = 15 * 60
"""Seconds between the worker's passes: new dates come into the booking window once a day, so
this only needs to be often enough to catch the day turning over."""


def fill_due(conn: sqlite3.Connection, key: str) -> int:
    """For the worker: fill every so often. Changes to the timetable fill straight away."""
    if clock.monotonic() - _last_filled.get(key, -FILL_EVERY) < FILL_EVERY:
        return 0
    _last_filled[key] = clock.monotonic()
    return fill(conn)["made"]


# --------------------------------------------------------------------------- changing the timetable


@dataclass(slots=True)
class Entry:
    type_id: str
    user_id: str
    weekday: int
    start_min: int
    starts_on: date
    room_id: str | None = None
    capacity: int | None = None
    ends_on: date | None = None


def _check(conn: sqlite3.Connection, entry: Entry) -> None:
    kind = conn.execute("SELECT kind FROM booking_types WHERE id = ?", (entry.type_id,)).fetchone()
    if kind is None or kind["kind"] != "group":
        raise ProblemError(422, "not-a-group", "Choose a group", "Only groups go on the timetable.")
    if not conn.execute("SELECT 1 FROM users WHERE id = ? AND active = 1", (entry.user_id,)).fetchone():
        raise ProblemError(422, "unknown-user", "Choose someone on the team who's switched on", None)
    if entry.room_id:
        room = conn.execute("SELECT * FROM rooms WHERE id = ? AND active = 1", (entry.room_id,)).fetchone()
        if room is None:
            raise ProblemError(422, "unknown-room", "Choose a room that's in use", None)
        if entry.capacity and entry.capacity > room["capacity"]:
            raise ProblemError(422, "room-too-small", f"{room['name']} holds {room['capacity']}", None)
    if entry.ends_on and entry.ends_on < entry.starts_on:
        raise ProblemError(422, "bad-dates", "It ends before it starts", None)


def add(conn: sqlite3.Connection, entry: Entry, *, actor: str) -> tuple[str, dict[str, int]]:
    _check(conn, entry)
    row_id = new_id("timetable")
    with transaction(conn):
        conn.execute(
            "INSERT INTO timetable (id, type_id, user_id, room_id, weekday, start_min, capacity, starts_on, ends_on,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row_id,
                entry.type_id,
                entry.user_id,
                entry.room_id,
                entry.weekday,
                entry.start_min,
                entry.capacity,
                entry.starts_on.isoformat(),
                entry.ends_on.isoformat() if entry.ends_on else None,
                now(),
                now(),
            ),
        )
        audit.record(conn, actor, "timetable.added", row_id, weekday=entry.weekday, start=entry.start_min)
    return row_id, fill(conn, only=row_id)


def _let_go(conn: sqlite3.Connection, row_id: str, *, after: date | None, actor: str) -> list[dict[str, Any]]:
    """Remove this row's sessions to come (on or after `after`, if given) that nobody has booked
    and nobody changed by hand. Returns the booked ones, which stay, for the team to check."""
    moment = utc_text(datetime.now(UTC))
    rows = conn.execute(
        "SELECT s.id, s.title, s.start_utc, s.changed,"
        f" (SELECT COUNT(*) FROM bookings b WHERE b.session_id = s.id AND b.{sessions.HOLDS_PLACE}) AS booked,"
        " (SELECT COUNT(*) FROM bookings b WHERE b.session_id = s.id) AS ever"
        " FROM group_sessions s WHERE s.timetable_id = ? AND s.status = 'scheduled' AND s.start_utc > ?"
        " AND (? IS NULL OR s.occurs_on >= ?) ORDER BY s.start_utc",
        (row_id, moment, after.isoformat() if after else None, after.isoformat() if after else None),
    ).fetchall()
    kept = []
    with transaction(conn):
        for row in rows:
            if row["booked"] or row["changed"]:
                kept.append(
                    {"id": row["id"], "title": row["title"], "start_utc": row["start_utc"], "booked": row["booked"]}
                )
            elif row["ever"]:
                # Places were cancelled in it: keep the record, out of the timetable's way.
                conn.execute(
                    "UPDATE group_sessions SET status = 'cancelled', timetable_id = NULL, updated_at = ? WHERE id = ?",
                    (now(), row["id"]),
                )
            else:
                conn.execute("DELETE FROM group_sessions WHERE id = ?", (row["id"],))
        conn.execute(
            "DELETE FROM timetable_skips WHERE timetable_id = ? AND (? IS NULL OR occurs_on >= ?)",
            (row_id, after.isoformat() if after else None, after.isoformat() if after else None),
        )
        if rows:
            audit.record(
                conn, actor, "timetable.sessions_removed", row_id, removed=len(rows) - len(kept), kept=len(kept)
            )
    return kept


def change(conn: sqlite3.Connection, row_id: str, entry: Entry, *, apply: Apply, actor: str) -> dict[str, Any]:
    """`future`: sessions to come that nobody has booked are remade; booked ones stay as they
    are and come back in `to_check`. `new`: only sessions still to be made change."""
    get(conn, row_id)
    _check(conn, entry)
    kept = _let_go(conn, row_id, after=None, actor=actor) if apply == "future" else []
    with transaction(conn):
        conn.execute(
            "UPDATE timetable SET type_id = ?, user_id = ?, room_id = ?, weekday = ?, start_min = ?, capacity = ?,"
            " starts_on = ?, ends_on = ?, updated_at = ? WHERE id = ?",
            (
                entry.type_id,
                entry.user_id,
                entry.room_id,
                entry.weekday,
                entry.start_min,
                entry.capacity,
                entry.starts_on.isoformat(),
                entry.ends_on.isoformat() if entry.ends_on else None,
                now(),
                row_id,
            ),
        )
        audit.record(conn, actor, "timetable.changed", row_id, apply=apply)
    return {"to_check": kept, **fill(conn, only=row_id)}


def end(conn: sqlite3.Connection, row_id: str, last_day: date | None, *, actor: str) -> dict[str, Any]:
    """Stop it after `last_day`, or remove it altogether (None). Sessions after that nobody
    booked go; booked ones stay and are listed in `to_check`."""
    get(conn, row_id)
    kept = _let_go(conn, row_id, after=last_day + timedelta(days=1) if last_day else None, actor=actor)
    with transaction(conn):
        if last_day is None:
            conn.execute("DELETE FROM timetable WHERE id = ?", (row_id,))
            audit.record(conn, actor, "timetable.removed", row_id)
        else:
            conn.execute(
                "UPDATE timetable SET ends_on = MAX(starts_on, ?), updated_at = ? WHERE id = ?",
                (last_day.isoformat(), now(), row_id),
            )
            audit.record(conn, actor, "timetable.ended", row_id, last_day=last_day.isoformat())
    return {"to_check": kept}


def retry(conn: sqlite3.Connection, row_id: str, day: str) -> dict[str, int]:
    with transaction(conn):
        conn.execute("DELETE FROM timetable_skips WHERE timetable_id = ? AND occurs_on = ?", (row_id, day))
    return fill(conn, only=row_id)


# --------------------------------------------------------------------------- reading


def listing(conn: sqlite3.Connection, *, today: date | None = None) -> dict[str, Any]:
    where = zone(conn)
    today = today or datetime.now(UTC).astimezone(where).date()
    rows = conn.execute(
        "SELECT r.*, t.name AS title, t.colour, t.duration, t.capacity AS type_capacity, u.name AS user_name,"
        " u.active AS user_active, m.name AS room_name"
        " FROM timetable r JOIN booking_types t ON t.id = r.type_id JOIN users u ON u.id = r.user_id"
        " LEFT JOIN rooms m ON m.id = r.room_id ORDER BY r.weekday, r.start_min, t.name"
    ).fetchall()
    entries = []
    for r in rows:
        entries.append(
            {
                "id": r["id"],
                "type_id": r["type_id"],
                "title": r["title"],
                "colour": r["colour"],
                "duration": r["duration"],
                "user_id": r["user_id"],
                "user_name": r["user_name"],
                "room_id": r["room_id"],
                "room_name": r["room_name"],
                "weekday": r["weekday"],
                "start_min": r["start_min"],
                "capacity": r["capacity"],
                "places": r["capacity"] or r["type_capacity"],
                "starts_on": r["starts_on"],
                "ends_on": r["ends_on"],
                "running": r["ends_on"] is None or r["ends_on"] >= today.isoformat(),
            }
        )
    skips = conn.execute(
        "SELECT k.*, t.name AS title FROM timetable_skips k JOIN timetable r ON r.id = k.timetable_id"
        " JOIN booking_types t ON t.id = r.type_id WHERE k.occurs_on >= ? ORDER BY k.occurs_on",
        (today.isoformat(),),
    ).fetchall()
    return {
        "time_zone": str(where),
        "entries": entries,
        "skipped": [
            {"timetable_id": k["timetable_id"], "occurs_on": k["occurs_on"], "title": k["title"], "reason": k["reason"]}
            for k in skips
        ],
    }


def needing_cover(conn: sqlite3.Connection, days: int = 14) -> list[dict[str, Any]]:
    start = datetime.now(UTC)
    found = sessions.listing(conn, start, start + timedelta(days=days))
    return [s for s in found if s.get("needs_cover")]
