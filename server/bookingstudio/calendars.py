"""
BookingStudio ·
server/bookingstudio/calendars.py

Connected calendars: reading busy times from an ICS address or a CalDAV calendar, so events in
someone's own calendar stop customers booking over them. Standards only (iCalendar and CalDAV),
so it works with Apple iCloud, Fastmail, Nextcloud, Proton and others, and with Google or
Outlook through their "secret address in iCal format".

The worker refreshes each calendar every few minutes; only the start and end of each event are
kept. Repeating events are expanded, free ("transparent") and cancelled events are left out,
and BookingStudio's own bookings are skipped when a calendar includes them (for example after
subscribing to the BookingStudio feed in Google and connecting Google back), so they don't
count twice.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import httpx
import icalendar
import recurring_ical_events

from . import secretbox
from .config import Settings
from .db import now, transaction, utc_text

LOOK_BACK = timedelta(days=1)
LOOK_AHEAD = timedelta(days=400)
REFRESH_EVERY = timedelta(minutes=10)
MAX_BYTES = 10 * 1024 * 1024
TIMEOUT = 20.0


class CalendarError(Exception):
    """Why a calendar couldn't be read, in words for the person who connected it."""


@dataclass(slots=True)
class Source:
    id: str
    kind: str
    url: str
    username: str
    password: str
    time_zone: str


def _client(transport: Any) -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, follow_redirects=True, transport=transport, headers={
        "User-Agent": "BookingStudio (+https://getstudioapps.com)",
    })  # fmt: skip


def normalise_url(url: str) -> str:
    url = url.strip()
    if url.startswith("webcal://"):
        url = "https://" + url[len("webcal://") :]
    if not url.startswith(("https://", "http://")):
        raise CalendarError("The address should start with https:// (or webcal://).")
    return url


def _fetch_ics(source: Source, transport: Any) -> list[bytes]:
    auth = (source.username, source.password) if source.username else None
    with _client(transport) as client:
        try:
            response = client.get(source.url, auth=auth)
        except httpx.HTTPError as error:
            raise CalendarError(f"Couldn't reach the calendar ({type(error).__name__}).") from None
    _check(response)
    return [response.content]


_REPORT = """<?xml version="1.0" encoding="utf-8"?>
<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:prop><c:calendar-data/></d:prop>
  <c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">
    <c:time-range start="{start}" end="{end}"/>
  </c:comp-filter></c:comp-filter></c:filter>
</c:calendar-query>"""


def _fetch_caldav(source: Source, start: datetime, end: datetime, transport: Any) -> list[bytes]:
    body = _REPORT.format(start=start.strftime("%Y%m%dT%H%M%SZ"), end=end.strftime("%Y%m%dT%H%M%SZ"))
    with _client(transport) as client:
        try:
            response = client.request(
                "REPORT",
                source.url,
                content=body.encode(),
                auth=(source.username, source.password),
                headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"},
            )
        except httpx.HTTPError as error:
            raise CalendarError(f"Couldn't reach the calendar ({type(error).__name__}).") from None
    _check(response)
    try:
        tree = ElementTree.fromstring(response.content)
    except ElementTree.ParseError:
        raise CalendarError("The server's answer wasn't a CalDAV calendar. Check the address.") from None
    found = [el.text.encode() for el in tree.iter("{urn:ietf:params:xml:ns:caldav}calendar-data") if el.text]
    return found


def _check(response: httpx.Response) -> None:
    if response.status_code in (401, 403):
        raise CalendarError("The calendar turned down the username or password.")
    if response.status_code == 404:
        raise CalendarError("There's no calendar at that address.")
    if response.status_code >= 400:
        raise CalendarError(f"The calendar server answered with an error ({response.status_code}).")
    if len(response.content) > MAX_BYTES:
        raise CalendarError("That calendar is too big to read (over 10 MB).")


def _as_utc(value: Any, zone: ZoneInfo, *, end: bool = False) -> datetime:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=zone)).astimezone(UTC)
    if isinstance(value, date):  # all day: midnight to midnight in the person's zone
        return datetime.combine(value, time(0), zone).astimezone(UTC)
    raise ValueError("not a date")


def busy_from(
    documents: list[bytes], start: datetime, end: datetime, time_zone: str
) -> list[tuple[datetime, datetime]]:
    """Busy periods between `start` and `end` in these iCalendar documents."""
    zone = ZoneInfo(time_zone)
    periods: list[tuple[datetime, datetime]] = []
    for document in documents:
        try:
            parsed = icalendar.Calendar.from_ical(document)
        except ValueError:
            raise CalendarError("That address didn't return a calendar (iCalendar) file.") from None
        for event in recurring_ical_events.of(parsed, skip_bad_series=True).between(start, end):
            if str(event.get("TRANSP", "")).upper() == "TRANSPARENT":
                continue
            if str(event.get("STATUS", "")).upper() == "CANCELLED":
                continue
            uid = str(event.get("UID", ""))
            if uid.startswith("bkg_"):  # one of our own bookings
                continue
            begin = event.get("DTSTART")
            if begin is None:
                continue
            finish = event.get("DTEND")
            a = _as_utc(begin.dt, zone)
            if finish is not None:
                b = _as_utc(finish.dt, zone)
            elif event.get("DURATION") is not None:
                b = a + event.get("DURATION").dt
            elif isinstance(begin.dt, datetime):
                b = a
            else:
                b = a + timedelta(days=1)
            if b > a:
                periods.append((a, b))
    return periods


def read(source: Source, transport: Any = None) -> list[tuple[datetime, datetime]]:
    moment = datetime.now(UTC)
    start, end = moment - LOOK_BACK, moment + LOOK_AHEAD
    if source.kind == "caldav":
        documents = _fetch_caldav(source, start, end, transport)
    else:
        documents = _fetch_ics(source, transport)
    return busy_from(documents, start, end, source.time_zone)


def load(conn: sqlite3.Connection, settings: Settings, source_id: str) -> Source:
    row = conn.execute(
        "SELECT c.*, u.time_zone FROM calendar_sources c JOIN users u ON u.id = c.user_id WHERE c.id = ?", (source_id,)
    ).fetchone()
    password = secretbox.decrypt(settings, row["password_enc"]) or "" if row["password_enc"] else ""
    return Source(row["id"], row["kind"], row["url"], row["username"], password, row["time_zone"])


def refresh(conn: sqlite3.Connection, settings: Settings, source_id: str, transport: Any = None) -> int:
    """Read the calendar again and replace its busy times. Returns how many it found; on
    failure keeps the last good busy times and records the error."""
    source = load(conn, settings, source_id)
    try:
        periods = read(source, transport)
    except CalendarError as error:
        with transaction(conn):
            conn.execute(
                "UPDATE calendar_sources SET last_error = ?, last_synced_at = ? WHERE id = ?",
                (str(error), now(), source_id),
            )
        raise
    with transaction(conn):
        conn.execute("DELETE FROM busy_times WHERE source_id = ?", (source_id,))
        conn.executemany(
            "INSERT INTO busy_times (source_id, start_utc, end_utc) VALUES (?, ?, ?)",
            [(source_id, utc_text(a), utc_text(b)) for a, b in periods],
        )
        conn.execute(
            "UPDATE calendar_sources SET last_error = '', last_synced_at = ?, events = ? WHERE id = ?",
            (now(), len(periods), source_id),
        )
    return len(periods)


def refresh_due(conn: sqlite3.Connection, settings: Settings, transport: Any = None) -> int:
    """Refresh every connected calendar not read in the last ten minutes."""
    cutoff = (datetime.now(UTC) - REFRESH_EVERY).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    rows = conn.execute(
        "SELECT id FROM calendar_sources WHERE active = 1 AND (last_synced_at IS NULL OR last_synced_at < ?)",
        (cutoff,),
    ).fetchall()
    done = 0
    for row in rows:
        try:
            refresh(conn, settings, row["id"], transport)
            done += 1
        except CalendarError:
            pass
    return done
