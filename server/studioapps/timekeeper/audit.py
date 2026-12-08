"""
Timekeeper ·
server/studioapps/timekeeper/audit.py

The audit log: who changed what, and when. Written inside the same transaction as the change,
so the log and the data never disagree.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from .db import now

KEEP = timedelta(days=366)


def record(conn: sqlite3.Connection, actor: str, action: str, target: str | None = None, **detail: Any) -> None:
    conn.execute(
        "INSERT INTO audit_log (at, actor, action, target, detail) VALUES (?, ?, ?, ?, ?)",
        (now(), actor, action, target, json.dumps(detail, default=str)),
    )


def recent(
    conn: sqlite3.Connection, *, target: str | None = None, limit: int = 100, before: int | None = None, offset: int = 0
) -> list[dict[str, Any]]:
    sql = "SELECT a.*, u.name AS actor_name FROM audit_log a LEFT JOIN users u ON u.id = a.actor WHERE 1=1"
    args: list[Any] = []
    if target:
        sql += " AND a.target = ?"
        args.append(target)
    if before:
        sql += " AND a.id < ?"
        args.append(before)
    sql += " ORDER BY a.id DESC LIMIT ? OFFSET ?"
    args += [limit, offset]
    return [
        {
            "id": r["id"],
            "at": r["at"],
            "actor": r["actor"],
            "actor_name": r["actor_name"],
            "action": r["action"],
            "target": r["target"],
            "detail": json.loads(r["detail"]),
        }
        for r in conn.execute(sql, args)
    ]


def count(conn: sqlite3.Connection, target: str | None = None) -> int:
    sql, args = (
        ("SELECT COUNT(*) FROM audit_log WHERE target = ?", (target,))
        if target
        else ("SELECT COUNT(*) FROM audit_log", ())
    )
    return int(conn.execute(sql, args).fetchone()[0])


def trim(conn: sqlite3.Connection) -> int:
    cutoff = (datetime.now(UTC) - KEEP).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return conn.execute("DELETE FROM audit_log WHERE at < ?", (cutoff,)).rowcount
