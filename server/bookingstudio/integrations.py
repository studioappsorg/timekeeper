"""
BookingStudio ·
server/bookingstudio/integrations.py

Webhooks and Studio Apps integrations. (Filled in from 0.9.)

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3


def queue_for_booking(conn: sqlite3.Connection, booking: sqlite3.Row, event: str) -> None:
    """Queue webhook deliveries and integration calls for a booking change."""


def deliver(
    conn: sqlite3.Connection, ctx: object, item: sqlite3.Row, payload: dict[str, object], transport: object
) -> bool:
    """Send one queued webhook or integration call."""
    return False
