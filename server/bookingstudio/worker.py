"""
BookingStudio ·
server/bookingstudio/worker.py

The background worker: runs inside the server process, every few seconds, for every account.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import FastAPI

from . import audit, tenancy
from .config import Settings
from .db import connect, transaction

log = logging.getLogger("bookingstudio")
INTERVAL = 5.0


def run_account(settings: Settings, account: str, transport: Any = None) -> dict[str, int]:
    """One pass of everything the worker does for one account. Returns counts, for tests."""
    conn = connect(tenancy.ready(settings, account))
    try:
        with transaction(conn):
            trimmed = audit.trim(conn)
        return {"trimmed": trimmed}
    finally:
        conn.close()


def run_once(settings: Settings, transport: Any = None) -> dict[str, dict[str, int]]:
    accounts = tenancy.all_accounts(settings)
    if not settings.hosted and settings.account not in accounts:
        accounts.append(settings.account)
    results = {}
    for account in accounts:
        try:
            results[account] = run_account(settings, account, transport)
        except Exception:  # one account's trouble mustn't stop the others
            log.exception("Background work failed for account %s", account)
    return results


async def run_forever(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    while True:
        try:
            await asyncio.to_thread(run_once, settings, app.state.http_transport)
        except Exception:
            log.exception("Background worker pass failed")
        await asyncio.sleep(INTERVAL)
