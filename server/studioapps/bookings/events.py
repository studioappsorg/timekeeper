"""
Bookings ·
server/studioapps/bookings/events.py

What happens after a booking changes: emails to the customer and the team, reminders,
webhooks and integrations. Everything here only queues work in the outbox, inside the same
transaction as the change; the worker sends it afterwards, so a slow mail server never holds up
or undoes a booking.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Literal

from . import outbox
from .db import parse_utc

Event = Literal[
    "created", "requested", "approved", "declined", "rescheduled", "cancelled", "no_show", "teacher_changed"
]

CUSTOMER_EVENTS = {"created", "requested", "approved", "declined", "rescheduled", "cancelled", "teacher_changed"}
TEAM_EVENTS = {"created", "requested", "rescheduled", "cancelled"}


def booking_changed(
    conn: sqlite3.Connection, booking_id: str, event: Event, *, by: str, notify_customer: bool = True
) -> None:
    """Queue everything that follows a booking change."""
    booking = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if booking is None:
        return
    if notify_customer and event in CUSTOMER_EVENTS:
        outbox.add(conn, "notify", {"audience": "customer", "event": event}, booking_id=booking_id)
    # The team member hears about changes they didn't make themselves (approval requests always).
    if event in TEAM_EVENTS and (by != booking["user_id"] or event == "requested"):
        outbox.add(conn, "notify", {"audience": "team", "event": event}, booking_id=booking_id)
    schedule_reminders(conn, booking)
    from .integrations import queue_for_booking

    queue_for_booking(conn, booking, event)


def schedule_reminders(conn: sqlite3.Connection, booking: sqlite3.Row) -> None:
    """Reminder emails for a confirmed booking, replacing any already queued."""
    outbox.drop_pending(conn, booking["id"], "reminder")
    if booking["status"] != "confirmed" or booking["type_id"] is None:
        return
    kind = conn.execute("SELECT reminders FROM booking_types WHERE id = ?", (booking["type_id"],)).fetchone()
    if kind is None:
        return
    start = parse_utc(booking["start_utc"])
    soon = datetime.now(UTC) + timedelta(minutes=5)
    for minutes in json.loads(kind["reminders"]):
        when = start - timedelta(minutes=minutes)
        if when > soon:
            outbox.add(
                conn, "reminder", {"start_utc": booking["start_utc"], "minutes": minutes},
                booking_id=booking["id"], run_at=when,
            )  # fmt: skip
