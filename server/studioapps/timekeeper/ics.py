"""
Timekeeper ·
server/studioapps/timekeeper/ics.py

Calendar files (iCalendar, RFC 5545): one for each booking, attached to its emails and offered
as "Add to calendar", and the private feeds people subscribe to from Google, Outlook or Apple
Calendar. Every change to a booking raises its SEQUENCE, so calendars update the event they
already have instead of adding another.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from .db import parse_utc

PRODID = "-//Studio Apps//Timekeeper//EN"


def escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Lines longer than 75 octets continue on the next line after a space (RFC 5545 3.1)."""
    data = line.encode()
    if len(data) <= 75:
        return line
    parts: list[str] = []
    start = 0
    while start < len(data):
        end = min(start + (75 if not parts else 74), len(data))
        while end < len(data) and (data[end] & 0xC0) == 0x80:  # don't split a UTF-8 character
            end -= 1
        parts.append(data[start:end].decode())
        start = end
    return "\r\n ".join(parts)


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


@dataclass(slots=True)
class Event:
    uid: str
    start: datetime
    end: datetime
    summary: str
    description: str = ""
    location: str = ""
    url: str = ""
    sequence: int = 0
    cancelled: bool = False
    tentative: bool = False
    organiser: tuple[str, str] | None = None
    """(name, email)"""


def event_lines(event: Event) -> list[str]:
    lines = [
        "BEGIN:VEVENT",
        f"UID:{event.uid}",
        f"DTSTAMP:{stamp(datetime.now(UTC))}",
        f"DTSTART:{stamp(event.start)}",
        f"DTEND:{stamp(event.end)}",
        f"SEQUENCE:{event.sequence}",
        f"SUMMARY:{escape(event.summary)}",
        "STATUS:" + ("CANCELLED" if event.cancelled else "TENTATIVE" if event.tentative else "CONFIRMED"),
    ]
    if event.description:
        lines.append(f"DESCRIPTION:{escape(event.description)}")
    if event.location:
        lines.append(f"LOCATION:{escape(event.location)}")
    if event.url:
        lines.append(f"URL:{event.url}")
    if event.organiser:
        name, email = event.organiser
        lines.append(f"ORGANIZER;CN={escape(name)}:mailto:{email}")
    lines.append("END:VEVENT")
    return lines


def calendar(events: Iterable[Event], *, name: str = "", method: str | None = "PUBLISH") -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN"]
    if method:
        lines.append(f"METHOD:{method}")
    if name:
        lines.append(f"X-WR-CALNAME:{escape(name)}")
    for event in events:
        lines += event_lines(event)
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"


def from_booking(row: dict[str, object], *, domain: str, summary: str, description: str, url: str = "") -> Event:
    return Event(
        uid=f"{row['id']}@{domain}",
        start=parse_utc(str(row["start_utc"])),
        end=parse_utc(str(row["end_utc"])),
        summary=summary,
        description=description,
        location=str(row.get("location_value") or ""),
        url=url,
        sequence=int(str(row.get("sequence") or 0)),
        cancelled=row["status"] in ("cancelled", "declined"),
        tentative=row["status"] == "pending",
    )
