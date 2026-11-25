"""
BookingStudio ·
server/bookingstudio/events.py

What happens after a booking changes: emails to the customer and the team, reminders,
webhooks and integrations. Everything here only queues work in the outbox, inside the same
transaction as the change; the worker sends it afterwards, so a slow mail server never holds up
or undoes a booking.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
from typing import Literal

Event = Literal["created", "requested", "approved", "declined", "rescheduled", "cancelled", "no_show"]


def booking_changed(
    conn: sqlite3.Connection, booking_id: str, event: Event, *, by: str, notify_customer: bool = True
) -> None:
    """Queue everything that follows a booking change. (Filled in from 0.6.)"""
