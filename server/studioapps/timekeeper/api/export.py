"""
Timekeeper ·
server/studioapps/timekeeper/api/export.py

/api/v1/export (owner only): your data, to keep or to take elsewhere. A complete copy of the
account's database (SQLite, readable by many tools), and bookings and customers as CSV for
spreadsheets.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import csv
import io
import os
import sqlite3
import tempfile
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from .. import audit
from ..db import transaction
from ..deps import Account, Db, OwnerPrincipal

router = APIRouter(prefix="/export", tags=["Export"])


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


@router.get("/backup", summary="A complete copy of the database")
def backup(request: Request, conn: Db, account: Account, person: OwnerPrincipal) -> FileResponse:
    """A consistent copy taken while the app keeps running. Stored passwords and keys in it are
    encrypted with the install's secret key, so they can't be read from the copy alone."""
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    target = sqlite3.connect(path)
    try:
        conn.backup(target)
    finally:
        target.close()
    with transaction(conn):
        audit.record(conn, person.actor, "export.backup")
    return FileResponse(
        path,
        media_type="application/vnd.sqlite3",
        filename=f"timekeeper-{account}-{_stamp()}.db",
        background=BackgroundTask(os.remove, path),
    )


def _csv(rows: list[list[object]], header: list[str], name: str) -> Response:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(
        "﻿" + out.getvalue(),  # a byte-order mark, so Excel reads accented names correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}-{_stamp()}.csv"'},
    )


@router.get("/bookings.csv", summary="Every booking, as CSV")
def bookings_csv(conn: Db, _: OwnerPrincipal) -> Response:
    rows = conn.execute(
        "SELECT b.id, b.start_utc, b.end_utc, b.status, b.title, u.name, c.name, c.email, c.phone, b.location_kind,"
        " b.location_value, b.customer_tz, b.answers, b.staff_notes, b.cancel_reason, b.created_at"
        " FROM bookings b JOIN users u ON u.id = b.user_id JOIN customers c ON c.id = b.customer_id"
        " ORDER BY b.start_utc"
    ).fetchall()
    header = [
        "id", "start_utc", "end_utc", "status", "type", "with", "customer", "email", "phone", "location_kind",
        "location", "customer_time_zone", "answers_json", "team_notes", "cancel_reason", "created_at",
    ]  # fmt: skip
    return _csv([list(r) for r in rows], header, "bookings")


@router.get("/customers.csv", summary="Every customer, as CSV")
def customers_csv(conn: Db, _: OwnerPrincipal) -> Response:
    rows = conn.execute(
        "SELECT id, name, email, phone, time_zone, notes, created_at FROM customers ORDER BY name COLLATE NOCASE"
    ).fetchall()
    return _csv(
        [list(r) for r in rows], ["id", "name", "email", "phone", "time_zone", "notes", "created_at"], "customers"
    )
