"""
Timekeeper ·
server/tests/test_calendars.py

Tests (0.8): connected calendars (ICS and CalDAV) block busy times, including repeating and
all-day events, but not free or cancelled ones or our own bookings; a bad address is caught
when connecting; private feeds list bookings; and the embed script and frame headers.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from studioapps.timekeeper import worker
from studioapps.timekeeper.config import Settings

from .test_booking import add_type, at, book, next_monday

MONDAY = next_monday()
TUESDAY = MONDAY + timedelta(days=1)


def ics_body() -> str:
    d = MONDAY.strftime("%Y%m%d")
    t = TUESDAY.strftime("%Y%m%d")
    week_before = (MONDAY - timedelta(days=7)).strftime("%Y%m%d")
    return "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:test",
        # Every Monday 10:00-11:00 Perth, starting a week before.
        "BEGIN:VEVENT", "UID:weekly@test", f"DTSTART;TZID=Australia/Perth:{week_before}T100000",
        f"DTEND;TZID=Australia/Perth:{week_before}T110000",
        "RRULE:FREQ=WEEKLY", "SUMMARY:Supervision", "END:VEVENT",
        # Free time: doesn't block.
        "BEGIN:VEVENT", "UID:free@test", f"DTSTART;TZID=Australia/Perth:{d}T130000",
        f"DTEND;TZID=Australia/Perth:{d}T140000", "TRANSP:TRANSPARENT", "END:VEVENT",
        # Cancelled: doesn't block.
        "BEGIN:VEVENT", "UID:cancelled@test", f"DTSTART;TZID=Australia/Perth:{d}T140000",
        f"DTEND;TZID=Australia/Perth:{d}T150000", "STATUS:CANCELLED", "END:VEVENT",
        # One of our own bookings coming back through the person's calendar: doesn't count twice.
        "BEGIN:VEVENT", "UID:bkg_01ABC@booking.test", f"DTSTART;TZID=Australia/Perth:{d}T150000",
        f"DTEND;TZID=Australia/Perth:{d}T160000", "END:VEVENT",
        # All day Tuesday.
        "BEGIN:VEVENT", "UID:allday@test", f"DTSTART;VALUE=DATE:{t}",
        f"DTEND;VALUE=DATE:{(TUESDAY + timedelta(days=1)).strftime('%Y%m%d')}", "END:VEVENT",
        "END:VCALENDAR",
    ]) + "\r\n"  # fmt: skip


def caldav_body() -> str:
    d = MONDAY.strftime("%Y%m%d")
    event = "\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:test", "BEGIN:VEVENT", "UID:dav@test",
        f"DTSTART:{d}T060000Z", f"DTEND:{d}T070000Z", "END:VEVENT", "END:VCALENDAR",
    ])  # fmt: skip
    return (
        '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
        f"<d:response><d:href>/cal/1.ics</d:href><d:propstat><d:prop><c:calendar-data>{event}</c:calendar-data>"
        "</d:prop></d:propstat></d:response></d:multistatus>"
    )


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/missing.ics":
        return httpx.Response(404)
    if request.method == "REPORT":
        if request.headers.get("authorization") is None:
            return httpx.Response(401)
        return httpx.Response(207, text=caldav_body())
    return httpx.Response(200, text=ics_body(), headers={"content-type": "text/calendar"})


@pytest.fixture
def remote(client: TestClient) -> None:
    client.app.state.http_transport = httpx.MockTransport(handler)  # type: ignore[attr-defined]


def free_on(client: TestClient, day: object) -> list[str]:
    url = f"/api/v1/public/users/olive-owner/types/consultation/slots?start={day}&end={day}&tz=Australia/Perth"
    times = client.get(url).json()["days"].get(str(day), [])
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return [
        datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(ZoneInfo("Australia/Perth")).strftime("%H:%M")
        for t in times
    ]


def test_ics_calendar_blocks_busy_times(client: TestClient, owner: dict[str, str], remote: None) -> None:
    add_type(client, owner)
    made = client.post(
        "/api/v1/calendars", json={"name": "Google", "url": "webcal://cal.example.com/me.ics"}, headers=owner
    )
    assert made.status_code == 201, made.text
    assert made.json()["url"] == "https://cal.example.com/me.ics" and made.json()["events"] >= 3
    monday = free_on(client, MONDAY)
    assert "10:00" not in monday  # the weekly meeting
    assert {"13:00", "14:00", "15:00"} <= set(monday)  # free, cancelled, and our own
    assert free_on(client, TUESDAY) == []  # all day


def test_caldav_calendar(client: TestClient, owner: dict[str, str], remote: None) -> None:
    add_type(client, owner)
    no_login = client.post(
        "/api/v1/calendars", json={"name": "iCloud", "kind": "caldav", "url": "https://dav.example.com/cal/"},
        headers=owner,
    )  # fmt: skip
    assert no_login.status_code == 422
    made = client.post(
        "/api/v1/calendars",
        json={"name": "iCloud", "kind": "caldav", "url": "https://dav.example.com/cal/", "username": "me",
              "password": "app-password"},
        headers=owner,
    )  # fmt: skip
    assert made.status_code == 201, made.text
    assert made.json()["has_password"] and "password" not in made.json()
    assert "14:00" not in free_on(client, MONDAY)  # 06:00Z is 14:00 in Perth


def test_bad_calendar_addresses_are_caught(client: TestClient, owner: dict[str, str], remote: None) -> None:
    missing = client.post(
        "/api/v1/calendars", json={"name": "X", "url": "https://cal.example.com/missing.ics"}, headers=owner
    )
    assert missing.status_code == 422 and "no calendar at that address" in missing.json()["detail"]
    assert client.get("/api/v1/calendars").json()["data"] == []


def test_worker_refreshes_calendars(
    client: TestClient, owner: dict[str, str], remote: None, settings: Settings
) -> None:
    client.post("/api/v1/calendars", json={"name": "G", "url": "https://cal.example.com/me.ics"}, headers=owner)
    assert worker.run_once(settings, httpx.MockTransport(handler))["main"]["calendars"] == 0  # read moments ago


def test_feeds(client: TestClient, owner: dict[str, str]) -> None:
    add_type(client, owner)
    book(client, at(MONDAY, 10))
    url = client.get("/api/v1/calendars/feed").json()["url"]
    assert url.startswith("http://booking.test/api/v1/feeds/") and url.endswith(".ics")
    path = url.removeprefix("http://booking.test")
    client.cookies.clear()
    feed = client.get(path)
    assert feed.status_code == 200 and "SUMMARY:Consultation: Cara Customer" in feed.text
    assert "METHOD" not in feed.text
    from .conftest import log_in

    owner = log_in(client, "owner@example.com")
    new = client.post("/api/v1/calendars/feed/reset", headers=owner).json()["url"]
    assert new != url
    client.cookies.clear()
    assert client.get(path).status_code == 404
    log_in(client, "owner@example.com")
    team = client.get("/api/v1/calendars/feed?everyone=true").json()["url"]
    client.cookies.clear()
    assert "Cara Customer" in client.get(team.removeprefix("http://booking.test")).text


def test_booking_pages_may_be_framed_but_the_app_may_not(client: TestClient) -> None:
    assert client.get("/book/someone").headers["content-security-policy"] == "frame-ancestors *"
    assert client.get("/settings").headers["content-security-policy"] == "frame-ancestors 'self'"
