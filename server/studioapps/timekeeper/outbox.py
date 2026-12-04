"""
Timekeeper ·
server/studioapps/timekeeper/outbox.py

Queueing work for the background worker (see migrations/004_outbox.sql).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from .db import now, utc_text

RETRY_GAPS = [timedelta(minutes=m) for m in (1, 5, 15, 60, 180, 360, 720)]
"""Gaps between tries; after the last, the item is marked failed (about 22 hours in all)."""


def add(
    conn: sqlite3.Connection,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    booking_id: str | None = None,
    run_at: datetime | None = None,
) -> int:
    stamp = now()
    cursor = conn.execute(
        "INSERT INTO outbox (kind, booking_id, payload, run_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (kind, booking_id, json.dumps(payload or {}), utc_text(run_at or datetime.now(UTC)), stamp, stamp),
    )
    return int(cursor.lastrowid or 0)


def drop_pending(conn: sqlite3.Connection, booking_id: str, kind: str) -> int:
    return conn.execute(
        "UPDATE outbox SET status = 'dropped', updated_at = ? WHERE booking_id = ? AND kind = ? AND status = 'pending'",
        (now(), booking_id, kind),
    ).rowcount


def due(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM outbox WHERE status = 'pending' AND run_at <= ? ORDER BY run_at, id LIMIT ?",
        (utc_text(datetime.now(UTC)), limit),
    ).fetchall()


def done(conn: sqlite3.Connection, item_id: int, status: str = "done") -> None:
    conn.execute(
        "UPDATE outbox SET status = ?, attempts = attempts + 1, updated_at = ? WHERE id = ?", (status, now(), item_id)
    )


def failed(conn: sqlite3.Connection, item: sqlite3.Row, error: str) -> None:
    attempts = item["attempts"] + 1
    if attempts > len(RETRY_GAPS):
        conn.execute(
            "UPDATE outbox SET status = 'failed', attempts = ?, last_error = ?, updated_at = ? WHERE id = ?",
            (attempts, error[:500], now(), item["id"]),
        )
        return
    conn.execute(
        "UPDATE outbox SET attempts = ?, last_error = ?, run_at = ?, updated_at = ? WHERE id = ?",
        (attempts, error[:500], utc_text(datetime.now(UTC) + RETRY_GAPS[attempts - 1]), now(), item["id"]),
    )


def problems(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    """Items that failed for good or are still being retried, newest first."""
    rows = conn.execute(
        "SELECT id, kind, booking_id, payload, status, attempts, last_error, run_at, updated_at FROM outbox"
        " WHERE status = 'failed' OR (status = 'pending' AND attempts > 0) ORDER BY updated_at DESC LIMIT ?",
        (limit,),
    )
    return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]


def retry(conn: sqlite3.Connection, item_id: int) -> bool:
    return bool(
        conn.execute(
            "UPDATE outbox SET status = 'pending', run_at = ?, updated_at = ? WHERE id = ? AND status = 'failed'",
            (utc_text(datetime.now(UTC)), now(), item_id),
        ).rowcount
    )
