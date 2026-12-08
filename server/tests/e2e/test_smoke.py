"""
Timekeeper ·
server/tests/e2e/test_smoke.py

The main paths in a real browser: first-run setup and the welcome steps, then a customer
booking from the public page (in a different time zone), and the booking on the team's calendar.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.e2e


def test_from_install_to_first_booking(server: str, page: Any, browser: Any) -> None:
    page.goto(server + "/")
    page.fill("#field-your-name", "Olive Owner")
    page.fill("#field-business-or-organisation", "Example Studio")
    page.fill("#field-email", "owner@example.com")
    page.fill("#field-password", "correct horse battery")
    page.select_option("#zone-your-time-zone", "Australia/Perth")
    page.click("button[type=submit]")
    page.wait_for_selector("text=Let's get you bookable")
    page.click(".step__body button[type=submit]")  # weekdays 9 to 5
    page.wait_for_selector("text=What people can book")
    page.fill("#field-name", "Consultation")
    page.click(".step__body button[type=submit]")
    link = page.locator(".copy code").inner_text()
    assert link.endswith("/book/olive-owner/consultation")

    customer = browser.new_context(timezone_id="America/New_York").new_page()
    customer.goto(link)
    customer.wait_for_selector(".time-button")
    assert customer.locator("#zone-times-are-in").input_value() == "America/New_York"
    customer.locator(".time-button").first.click()
    customer.fill("input[autocomplete=name]", "Cara Customer")
    customer.fill("input[type=email]", "cara@example.com")
    customer.click("button:has-text('Book')")
    customer.wait_for_selector("text=You're booked")
    assert "America/New York" in customer.locator(".public__summary").inner_text()

    page.goto(server + "/bookings")
    page.click(".segmented >> text=List")
    page.wait_for_selector("text=Cara Customer")
