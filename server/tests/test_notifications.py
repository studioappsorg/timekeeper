"""
Timekeeper ·
server/tests/test_notifications.py

Tests (0.6–0.7): emails go out after the booking is saved, not during it; confirmations carry
a calendar file; reminders follow the booking when it moves and stop when it's cancelled;
owners can reword messages; failed sends are retried; and the team's booking screens.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from studioapps.timekeeper import worker
from studioapps.timekeeper.config import Settings
from studioapps.timekeeper.db import connect

from .conftest import FakeSMTP, body_of
from .test_booking import add_type, at, book, next_monday


def run_worker(settings: Settings) -> dict[str, int]:
    return worker.run_once(settings)["main"]


def outbox(settings: Settings, status: str = "pending") -> list[str]:
    conn = connect(settings.database_path("main"))
    rows = [r["kind"] for r in conn.execute("SELECT kind FROM outbox WHERE status = ?", (status,))]
    conn.close()
    return rows


def test_booking_emails_the_customer_and_the_team(
    client: TestClient, with_email: dict[str, str], settings: Settings
) -> None:
    add_type(client, with_email, instructions="Park behind the building.")
    made = book(client, at(next_monday(), 10)).json()
    assert FakeSMTP.sent == []  # nothing is sent while booking
    counts = run_worker(settings)
    assert counts["sent"] == 2
    customer, team = sorted(FakeSMTP.sent, key=lambda m: m["To"] != "cara@example.com")
    assert customer["Subject"].startswith("Booked: Consultation on ")
    text = body_of(customer)
    assert "Park behind the building." in text and f"/manage/{made['token']}" in text
    assert "(Europe/London)" in text  # the customer's own zone
    assert customer["Reply-To"] == "owner@example.com"
    calendar = [p for p in customer.iter_attachments() if p.get_filename() == "booking.ics"]
    assert calendar and "BEGIN:VEVENT" in calendar[0].get_content()
    assert team["To"] == "owner@example.com" and team["Subject"].startswith("New booking: Cara Customer")
    assert "My chart" in body_of(team)  # their answers
    assert "(Australia/Perth)" in body_of(team)


def test_reminders_follow_the_booking(client: TestClient, with_email: dict[str, str], settings: Settings) -> None:
    add_type(client, with_email, reminders=[1440, 60])
    monday = next_monday()
    token = book(client, at(monday, 10)).json()["token"]
    assert outbox(settings).count("reminder") == 2
    client.post(f"/api/v1/public/manage/{token}/reschedule", json={"start": at(monday, 14)})
    assert outbox(settings).count("reminder") == 2
    assert outbox(settings, "dropped").count("reminder") == 2
    client.post(f"/api/v1/public/manage/{token}/cancel", json={})
    assert outbox(settings).count("reminder") == 0


def test_a_due_reminder_for_a_moved_booking_is_skipped(
    client: TestClient, with_email: dict[str, str], settings: Settings
) -> None:
    add_type(client, with_email)
    book(client, at(next_monday(), 10))
    run_worker(settings)
    FakeSMTP.sent = []
    conn = connect(settings.database_path("main"))
    with conn:
        conn.execute("UPDATE outbox SET run_at = '2000-01-01T00:00:00Z' WHERE kind = 'reminder'")
    conn.close()
    assert run_worker(settings)["sent"] == 1
    assert FakeSMTP.sent[0]["Subject"].startswith("Reminder: Consultation")
    conn = connect(settings.database_path("main"))
    with conn:  # a stale reminder (the booking has moved since it was queued)
        conn.execute(
            "INSERT INTO outbox (kind, booking_id, payload, run_at, created_at, updated_at)"
            ' SELECT \'reminder\', id, \'{"start_utc": "2001-01-01T00:00:00Z", "minutes": 60}\','
            " '2000-01-01T00:00:00Z', 'x', 'x' FROM bookings"
        )
    conn.close()
    assert run_worker(settings)["skipped"] == 1


def test_failed_sends_are_retried_then_reported(
    client: TestClient, with_email: dict[str, str], settings: Settings
) -> None:
    add_type(client, with_email)
    book(client, at(next_monday(), 10))
    FakeSMTP.fail = True
    assert run_worker(settings)["failed"] == 2
    problems = client.get("/api/v1/email/problems").json()["data"]
    assert len(problems) == 2 and "turned the message down" in problems[0]["last_error"]
    assert run_worker(settings)["failed"] == 0  # waiting a minute before the next try
    conn = connect(settings.database_path("main"))
    with conn:
        conn.execute("UPDATE outbox SET attempts = 7, run_at = '2000-01-01T00:00:00Z' WHERE status = 'pending'")
    conn.close()
    run_worker(settings)
    assert outbox(settings, "failed").count("notify") == 2
    FakeSMTP.fail = False
    item = client.get("/api/v1/email/problems").json()["data"][0]
    assert client.post(f"/api/v1/email/problems/{item['id']}/retry", headers=with_email).status_code == 200
    assert run_worker(settings)["sent"] == 1


def test_owners_reword_messages(client: TestClient, with_email: dict[str, str], settings: Settings) -> None:
    found = client.get("/api/v1/email/templates").json()
    assert "manage_link" in found["placeholders"]
    client.put(
        "/api/v1/email/templates/customer/created",
        json={"subject": "See you {date}!", "body": "Hi {customer_name}. {manage_link}", "enabled": True},
        headers=with_email,
    )
    client.put(
        "/api/v1/email/templates/team/created",
        json={"subject": "x", "body": "x", "enabled": False},
        headers=with_email,
    )
    preview = client.post(
        "/api/v1/email/templates/customer/created/preview",
        json={"subject": "See you {date}!", "body": "Hi {customer_name}."},
        headers=with_email,
    ).json()
    assert preview["text"] == "Hi Cara Customer."
    add_type(client, with_email)
    book(client, at(next_monday(), 10))
    run_worker(settings)
    [message] = FakeSMTP.sent
    assert message["Subject"].startswith("See you ") and body_of(message).startswith("Hi Cara Customer.")
    client.delete("/api/v1/email/templates/customer/created", headers=with_email)
    assert client.get("/api/v1/email/templates").json()["templates"]["customer"]["created"]["changed"] is False


def test_calendar_file_from_the_manage_link(client: TestClient, owner: dict[str, str]) -> None:
    add_type(client, owner)
    token = book(client, at(next_monday(), 10)).json()["token"]
    ics = client.get(f"/api/v1/public/manage/{token}/calendar.ics")
    assert ics.headers["content-type"].startswith("text/calendar")
    assert "SUMMARY:Consultation with Olive Owner" in ics.text and "STATUS:CONFIRMED" in ics.text


def test_staff_screens(client: TestClient, with_email: dict[str, str], settings: Settings) -> None:
    kind = add_type(client, with_email)
    monday = next_monday()
    made = client.post(
        "/api/v1/bookings",
        json={"type_id": kind["id"], "start": at(monday, 9), "answers": {"topic": "Walk-in"},
              "customer": {"name": "Pat Phone", "email": "pat@example.com", "time_zone": "Australia/Sydney"},
              "staff_notes": "Called in"},
        headers=with_email,
    ).json()  # fmt: skip
    week = client.get(
        "/api/v1/bookings",
        params={"start": datetime.now(UTC).isoformat(), "end": (datetime.now(UTC) + timedelta(days=30)).isoformat()},
    ).json()["data"]
    assert [b["customer_name"] for b in week] == ["Pat Phone"]
    detail = client.get(f"/api/v1/bookings/{made['id']}").json()
    assert detail["staff_notes"] == "Called in" and detail["history"][0]["action"] == "booking.created"
    moves = client.get(f"/api/v1/bookings/{made['id']}/slots", params={"start": monday.isoformat(), "days": 1}).json()
    assert len(moves["days"][monday.isoformat()]) == 8  # its own time counts as free
    run_worker(settings)
    FakeSMTP.sent = []
    moved = client.post(
        f"/api/v1/bookings/{made['id']}/reschedule", json={"start": at(monday, 11)}, headers=with_email
    ).json()
    assert moved["start_utc"].startswith(datetime.fromisoformat(at(monday, 11)).astimezone(UTC).strftime("%Y-%m-%dT%H"))
    run_worker(settings)
    assert [m["To"] for m in FakeSMTP.sent] == ["pat@example.com"]  # staff moved it: no email to themselves
    assert "(Australia/Sydney)" in body_of(FakeSMTP.sent[0])
    cancelled = client.post(
        f"/api/v1/bookings/{made['id']}/cancel", json={"reason": "Unwell", "notify": False}, headers=with_email
    ).json()
    assert cancelled["status"] == "cancelled"
    FakeSMTP.sent = []
    run_worker(settings)
    assert FakeSMTP.sent == []


def test_forgetting_a_customer(client: TestClient, owner: dict[str, str]) -> None:
    add_type(client, owner)
    book(client, at(next_monday(), 10))
    [customer] = client.get("/api/v1/customers").json()["data"]
    done = client.post(f"/api/v1/customers/{customer['id']}/forget", headers=owner).json()
    assert len(done["cancelled"]) == 1
    after = client.get(f"/api/v1/customers/{customer['id']}").json()
    assert after["name"] == "Removed customer" and after["history"][0]["answers"] == []
