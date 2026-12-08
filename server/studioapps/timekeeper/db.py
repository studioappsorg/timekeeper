"""
Timekeeper ·
server/studioapps/timekeeper/db.py

SQLite access, transactions and schema migrations (the shared studioapps.common.db).

Repositories never open transactions themselves. Each API write runs inside a
single `transaction()`, so a request either fully applies or not at all.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import UTC, datetime

from studioapps.common.db import connect, migrate_database, now, transaction

from .config import Settings

__all__ = ["connect", "migrate", "now", "parse_utc", "transaction", "utc_text"]

MIGRATIONS = "studioapps.timekeeper.migrations"


def utc_text(moment: datetime) -> str:
    """How appointment times are stored: UTC to the second, always the same width, so they
    compare correctly as text (the overlap trigger relies on this)."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def migrate(settings: Settings, account: str) -> list[str]:
    """Apply an account's pending migrations in order, in one transaction. Returns their file
    names.

    An existing database is copied to the account's backups folder before anything changes.
    """
    return migrate_database(settings.database_path(account), MIGRATIONS, settings.backup_dir(account), account)
