"""Behind StudioHub every email goes through the hub (StudioHub design §5.3): booking emails are
handed to it, with their calendar file, and never sent through Timekeeper's own SMTP."""

from __future__ import annotations

import base64
import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from studioapps.timekeeper import mail, worker
from studioapps.timekeeper.config import Settings
from studioapps.timekeeper.db import connect

from .test_automations import act, booking, ready
from .test_hub import BASE, app, behind, person  # noqa: F401  (fixtures)


class Hub:
    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any], dict[str, str]]] = []
        self.down = False

    def __call__(self, url: str, *, json: dict[str, Any], headers: dict[str, str], timeout: float) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("connection refused")
        self.sent.append((url, json, headers))
        return httpx.Response(202, json={"id": "mail_1", "status": "waiting"})


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> Hub:
    found = Hub()
    monkeypatch.setattr(mail, "HUB_POST", found)
    return found


def test_booking_emails_go_through_the_hub(app: TestClient, behind: Settings, hub: Hub) -> None:  # noqa: F811
    shown = app.get(f"{BASE}/email", headers=person())
    assert shown.status_code == 200 and shown.json() == {"configured": False, "through_hub": True}

    type_id = ready(app)
    made = act(app, "booking.create", booking(type_id), "run_01:1")
    assert made.status_code == 200, made.text
    worker.run_account(behind, "acme")

    to_customer = [body for url, body, _ in hub.sent if body["to"] == "sam@example.com"]
    assert to_customer, hub.sent
    url, body, headers = next((u, b, h) for u, b, h in hub.sent if b["to"] == "sam@example.com")
    assert url == "http://hub:8090/_hub/api/apps/timekeeper/accounts/acme/mail"
    assert headers["Authorization"].startswith("Bearer ")
    assert "Consultation" in body["subject"] and body["text"] and body.get("html")
    [calendar] = body["attachments"]
    assert calendar["filename"] == "booking.ics" and calendar["content_type"] == "text/calendar"
    assert b"BEGIN:VCALENDAR" in base64.b64decode(calendar["content"])


def test_a_hub_that_cant_be_reached_means_a_retry_not_another_way(
    app: TestClient,  # noqa: F811
    behind: Settings,  # noqa: F811
    hub: Hub,
) -> None:
    hub.down = True
    type_id = ready(app)
    act(app, "booking.create", booking(type_id), "run_01:1")
    worker.run_account(behind, "acme")
    conn = connect(behind.database_path("acme"))
    try:
        rows = conn.execute("SELECT status, last_error FROM outbox WHERE kind = 'notify'").fetchall()
    finally:
        conn.close()
    assert rows and all("Couldn't reach StudioHub" in (r["last_error"] or "") for r in rows), [dict(r) for r in rows]
    assert all(r["status"] != "done" for r in rows)

    hub.down = False
    conn = connect(behind.database_path("acme"))
    try:
        conn.execute("UPDATE outbox SET run_at = '2000-01-01T00:00:00Z'")
        conn.commit()
    finally:
        conn.close()
    worker.run_account(behind, "acme")
    assert any(b["to"] == "sam@example.com" for _, b, _ in hub.sent)


def test_the_test_message_goes_through_the_hub_too(app: TestClient, hub: Hub) -> None:  # noqa: F811
    sent = app.post(f"{BASE}/email/test", json={"to": "ada@example.com"}, headers=person())
    assert sent.status_code == 200, sent.text
    assert [(b["to"], b["subject"]) for _, b, _ in hub.sent] == [("ada@example.com", "Timekeeper: test message")]
    assert json.dumps(hub.sent[0][1]).count("attachments") == 1
