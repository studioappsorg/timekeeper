"""
BookingStudio ·
server/tests/test_time_zones.py

Tests (1.0): time zones and daylight saving, end to end through the booking page. Hours are kept
in the team member's own zone, so 9am stays 9am for them when their clocks change, while each
customer sees the same moments in their own zone, on their own dates.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from .test_booking import CONSULT


def setup_london(client: TestClient, owner: dict[str, str]) -> None:
    client.patch("/api/v1/me", json={"time_zone": "Europe/London"}, headers=owner)
    response = client.post("/api/v1/types", json={**CONSULT, "max_days_ahead": 730, "questions": []}, headers=owner)
    assert response.status_code == 201


def local_times(client: TestClient, day: str, tz: str, viewer: str) -> list[str]:
    url = f"/api/v1/public/users/olive-owner/types/consultation/slots?start={day}&end={day}&tz={tz}"
    found = client.get(url).json()["days"].get(day, [])
    return [
        datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(ZoneInfo(viewer)).strftime("%H:%M") for t in found
    ]


def test_nine_to_five_in_london_either_side_of_the_clocks_changing(client: TestClient, owner: dict[str, str]) -> None:
    setup_london(client, owner)
    # British Summer Time starts on Sunday 28 March 2027.
    for day in ("2027-03-26", "2027-03-29"):
        times = local_times(client, day, "Europe/London", "Europe/London")
        assert times[0] == "09:00" and times[-1] == "16:00" and len(times) == 8


def test_a_customer_in_perth_sees_london_hours_move(client: TestClient, owner: dict[str, str]) -> None:
    setup_london(client, owner)
    # Friday before the change: 09:00 GMT is 17:00 in Perth. Monday after: 09:00 BST is 16:00.
    friday = local_times(client, "2027-03-26", "Australia/Perth", "Australia/Perth")
    monday = local_times(client, "2027-03-29", "Australia/Perth", "Australia/Perth")
    assert friday[:2] == ["00:00", "17:00"]  # Thursday's 16:00 GMT is just after midnight in Perth
    assert monday[0] == "16:00"
    # Late London slots fall on the next day for the customer: grouped by *their* dates.
    saturday = local_times(client, "2027-03-27", "Australia/Perth", "Australia/Perth")
    assert saturday == ["00:00"]  # Friday 16:00 GMT


def test_booking_across_the_change_keeps_the_customers_zone(client: TestClient, owner: dict[str, str]) -> None:
    setup_london(client, owner)
    start = datetime(2027, 3, 29, 9, 0, tzinfo=ZoneInfo("Europe/London")).isoformat()
    made = client.post(
        "/api/v1/public/users/olive-owner/types/consultation/book",
        json={"start": start, "name": "Kim", "email": "kim@example.com", "time_zone": "America/New_York"},
    )
    assert made.status_code == 201, made.text
    assert made.json()["start_utc"] == "2027-03-29T08:00:00Z"
    assert made.json()["time_zone"] == "America/New_York"


def test_unknown_customer_zones_fall_back_to_utc(client: TestClient, owner: dict[str, str]) -> None:
    setup_london(client, owner)
    found = client.get(
        "/api/v1/public/users/olive-owner/types/consultation/slots?start=2027-03-29&end=2027-03-29&tz=Nowhere/Land"
    ).json()
    assert found["time_zone"] == "UTC"
