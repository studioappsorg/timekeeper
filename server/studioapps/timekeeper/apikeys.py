"""
Timekeeper ·
server/studioapps/timekeeper/apikeys.py

API keys for integrations: `Authorization: Bearer bsk_…`.

A key acts with the owner's rights. Only its SHA-256 is stored, so the full key is shown once,
when it's made.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
from typing import Any

from .db import now
from .ids import new_id

PREFIX = "bsk_"


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create(conn: sqlite3.Connection, name: str, created_by: str) -> tuple[str, str]:
    """Returns (id, the full key)."""
    key = PREFIX + secrets.token_urlsafe(32)
    key_id = new_id("api_key")
    conn.execute(
        "INSERT INTO api_keys (id, name, prefix, key_hash, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (key_id, name, key[:10], _hash(key), created_by, now()),
    )
    return key_id, key


def check(conn: sqlite3.Connection, key: str) -> dict[str, Any] | None:
    if not key.startswith(PREFIX):
        return None
    row = conn.execute(
        "SELECT id, name, last_used_at FROM api_keys WHERE key_hash = ? AND revoked_at IS NULL", (_hash(key),)
    ).fetchone()
    if row is None:
        return None
    stamp = now()
    if (row["last_used_at"] or "")[:16] != stamp[:16]:  # at most one write a minute per key
        conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (stamp, row["id"]))
    return {"id": row["id"], "name": row["name"]}


def listing(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, prefix, created_at, last_used_at FROM api_keys WHERE revoked_at IS NULL"
            " ORDER BY created_at"
        )
    ]


def revoke(conn: sqlite3.Connection, key_id: str) -> bool:
    return bool(
        conn.execute("UPDATE api_keys SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL", (now(), key_id)).rowcount
    )
