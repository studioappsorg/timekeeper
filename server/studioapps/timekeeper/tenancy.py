"""
Timekeeper ·
server/studioapps/timekeeper/tenancy.py

Accounts (organisations): which one a request is for, and their database files.

Each account's data is its own SQLite file, so one account can never read another's, one busy
account never holds another's write lock, and an account is backed up, exported or deleted by
copying or removing its folder.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import re
import shutil
import threading
from pathlib import Path

from .config import Settings
from .db import migrate

ACCOUNT_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
"""Lower case and DNS-safe, because on hosted it's the account's subdomain."""

_migrated: set[Path] = set()
_lock = threading.Lock()


def valid_name(name: str) -> bool:
    return bool(ACCOUNT_NAME.match(name))


def from_host(settings: Settings, host: str) -> str | None:
    """`mycompany.getstudioapps.com` → `mycompany` (hosted installs only)."""
    host = host.split(":", 1)[0].strip().lower().rstrip(".")
    suffix = "." + settings.hosted_domain
    if not host.endswith(suffix):
        return None
    name = host[: -len(suffix)]
    return name if valid_name(name) else None


def exists(settings: Settings, account: str) -> bool:
    return settings.database_path(account).exists()


def ready(settings: Settings, account: str) -> Path:
    """The account's database, migrated (once per process). Self-hosted installs make their one
    account on first use; hosted accounts must have been created first."""
    path = settings.database_path(account)
    if path in _migrated:
        return path
    with _lock:
        if path not in _migrated:
            migrate(settings, account)
            _migrated.add(path)
    return path


def create(settings: Settings, account: str) -> Path:
    if not valid_name(account):
        raise ValueError("Account names are lower-case letters, digits and hyphens.")
    return ready(settings, account)


def delete(settings: Settings, account: str) -> None:
    """Remove an account and everything in it. There's no undo."""
    folder = settings.account_dir(account)
    _migrated.discard(settings.database_path(account))
    if folder.exists():
        shutil.rmtree(folder)
    parent = folder.parent
    if parent.exists() and not any(parent.iterdir()):
        parent.rmdir()


def all_accounts(settings: Settings) -> list[str]:
    if not settings.data_dir.exists():
        return []
    return sorted(
        p.parent.parent.name
        for p in settings.data_dir.glob(f"*/{settings.account_dir('x').name}/timekeeper.db")
        if valid_name(p.parent.parent.name)
    )


def forget_migrations() -> None:
    """Tests start each case with a fresh data folder."""
    _migrated.clear()
