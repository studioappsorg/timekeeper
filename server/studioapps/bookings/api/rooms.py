"""
Bookings ·
server/studioapps/bookings/api/rooms.py

/api/v1/rooms: where group sessions run, and how many each holds. Optional: a business with
one space doesn't need any. Everyone sees them; the owner changes them.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Response
from pydantic import Field

from .. import audit
from ..db import now, transaction, utc_text
from ..deps import Db, OwnerPrincipal, UserPrincipal
from ..errors import not_found
from ..ids import new_id
from ..schemas import Strict

router = APIRouter(prefix="/rooms", tags=["Rooms"])


class RoomIn(Strict):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    capacity: Annotated[int, Field(ge=1, le=1000)]
    active: bool = True


def serialise(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "capacity": row["capacity"],
        "active": bool(row["active"]),
        "position": row["position"],
    }


def _get(conn: sqlite3.Connection, room_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if row is None:
        raise not_found("Room", room_id)
    found: sqlite3.Row = row
    return found


@router.get("", summary="Rooms")
def list_rooms(conn: Db, _: UserPrincipal) -> dict[str, Any]:
    rows = conn.execute("SELECT * FROM rooms ORDER BY active DESC, position, name").fetchall()
    return {"data": [serialise(r) for r in rows]}


@router.post("", status_code=201, summary="Add a room")
def add_room(body: RoomIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    room_id = new_id("room")
    with transaction(conn):
        position = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM rooms").fetchone()[0]
        conn.execute(
            "INSERT INTO rooms (id, name, capacity, position, active, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (room_id, body.name.strip(), body.capacity, position, int(body.active), now(), now()),
        )
        audit.record(conn, person.actor, "room.added", room_id, name=body.name)
    return serialise(_get(conn, room_id))


@router.put("/{room_id}", summary="Change a room")
def put_room(room_id: str, body: RoomIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    """Sessions already made keep their number of places; a smaller room is listed in the
    answer's `too_small` with the upcoming sessions that now have more places than it holds."""
    _get(conn, room_id)
    with transaction(conn):
        conn.execute(
            "UPDATE rooms SET name = ?, capacity = ?, active = ?, updated_at = ? WHERE id = ?",
            (body.name.strip(), body.capacity, int(body.active), now(), room_id),
        )
        audit.record(conn, person.actor, "room.changed", room_id, name=body.name, capacity=body.capacity)
    too_small = conn.execute(
        "SELECT id, title, start_utc, capacity FROM group_sessions WHERE room_id = ? AND status = 'scheduled'"
        " AND start_utc > ? AND capacity > ? ORDER BY start_utc",
        (room_id, utc_text(datetime.now(UTC)), body.capacity),
    ).fetchall()
    return {**serialise(_get(conn, room_id)), "too_small": [dict(r) for r in too_small]}


@router.delete("/{room_id}", status_code=204, summary="Remove a room")
def delete_room(room_id: str, conn: Db, person: OwnerPrincipal) -> Response:
    """Sessions that used it keep running, with no room."""
    _get(conn, room_id)
    with transaction(conn):
        conn.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
        audit.record(conn, person.actor, "room.removed", room_id)
    return Response(status_code=204)
