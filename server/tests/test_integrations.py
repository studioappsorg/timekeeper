"""
Timekeeper ·
server/tests/test_integrations.py

Tests (0.9): API keys; signed webhooks; Campaign newsletter sign-ups (only for customers who
ticked the box). Behind StudioHub is tested in test_hub.py.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
import hmac
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from studioapps.timekeeper import worker
from studioapps.timekeeper.config import Settings

from .test_booking import add_type, at, book, next_monday

received: list[httpx.Request] = []


def remote(request: httpx.Request) -> httpx.Response:
    received.append(request)
    url = str(request.url)
    if url.startswith("https://hooks.example.com/broken"):
        return httpx.Response(500)
    if url.startswith("https://hooks.example.com"):
        return httpx.Response(200)
    if url.startswith("https://mail.example.com/api/v1/lists/lst_news"):
        if request.method == "GET":
            return httpx.Response(200, json={"id": "lst_news", "name": "Newsletter"})
        return httpx.Response(200, json={"added": ["con_1"]})
    if url.startswith("https://mail.example.com/api/v1/lists/"):
        return httpx.Response(404)
    if url.startswith("https://mail.example.com/api/v1/contacts?email="):
        return httpx.Response(200, json={"data": [{"id": "con_1"}]})
    if url == "https://mail.example.com/api/v1/contacts":
        body = json.loads(request.content)
        return httpx.Response(409 if body["email"] == "known@example.com" else 201, json={"id": "con_2"})
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def network(client: TestClient) -> httpx.MockTransport:
    received.clear()
    transport = httpx.MockTransport(remote)
    client.app.state.http_transport = transport  # type: ignore[attr-defined]
    return transport


def run(settings: Settings, transport: httpx.MockTransport) -> dict[str, int]:
    return worker.run_once(settings, transport)["main"]


def test_api_keys(client: TestClient, owner: dict[str, str]) -> None:
    made = client.post("/api/v1/api-keys", json={"name": "Zapier"}, headers=owner).json()
    assert made["key"].startswith("tkk_")
    client.cookies.clear()
    bearer = {"Authorization": f"Bearer {made['key']}"}
    assert client.get("/api/v1/bookings", headers=bearer).status_code == 200
    kind = client.get("/api/v1/types?everyone=true", headers=bearer)
    assert kind.status_code == 200
    assert client.post("/api/v1/api-keys", json={"name": "x"}, headers=bearer).status_code == 403
    assert client.get("/api/v1/auth/me", headers=bearer).status_code == 403  # people only
    assert client.get("/api/v1/bookings", headers={"Authorization": "Bearer tkk_wrong"}).status_code == 401
    from .conftest import log_in

    owner = log_in(client, "owner@example.com")
    client.delete(f"/api/v1/api-keys/{made['id']}", headers=owner)
    client.cookies.clear()
    assert client.get("/api/v1/bookings", headers=bearer).status_code == 401


def test_webhooks_are_signed(
    client: TestClient, owner: dict[str, str], settings: Settings, network: httpx.MockTransport
) -> None:
    hook = client.post(
        "/api/v1/webhooks",
        json={"name": "Ledger", "url": "https://hooks.example.com/in", "events": ["created", "cancelled"]},
        headers=owner,
    ).json()
    client.post("/api/v1/webhooks", json={"name": "Broken", "url": "https://hooks.example.com/broken"}, headers=owner)
    add_type(client, owner)
    token = book(client, at(next_monday(), 10)).json()["token"]
    client.post(f"/api/v1/public/manage/{token}/reschedule", json={"start": at(next_monday(), 11)})
    counts = run(settings, network)
    assert counts["failed"] == 2  # the broken one, for both events
    [delivered] = [r for r in received if str(r.url) == "https://hooks.example.com/in"]
    body = delivered.content
    expected = "sha256=" + hmac.new(hook["secret"].encode(), body, hashlib.sha256).hexdigest()
    assert delivered.headers["X-Timekeeper-Signature"] == expected
    message = json.loads(body)
    assert message["event"] == "booking.created" and message["booking"]["customer"]["email"] == "cara@example.com"
    assert client.post(f"/api/v1/webhooks/{hook['id']}/test", headers=owner).json() == {"sent": True}


def test_campaign_only_for_those_who_ask(
    client: TestClient, owner: dict[str, str], settings: Settings, network: httpx.MockTransport
) -> None:
    wrong = client.put(
        "/api/v1/integrations/campaign",
        json={"url": "https://mail.example.com", "api_key": "ms_key", "list_id": "lst_nope"},
        headers=owner,
    )
    assert wrong.status_code == 422 and "no list" in wrong.json()["title"]
    ok = client.put(
        "/api/v1/integrations/campaign",
        json={"url": "https://mail.example.com", "api_key": "ms_key", "list_id": "lst_news"},
        headers=owner,
    ).json()
    assert ok["campaign"]["list_name"] == "Newsletter" and "key" not in ok["campaign"]
    add_type(client, owner, newsletter=True)
    monday = next_monday()
    book(client, at(monday, 9), email="no@example.com")  # didn't tick the box
    book(client, at(monday, 10), email="yes@example.com", newsletter=True)
    book(client, at(monday, 11), email="known@example.com", newsletter=True)
    received.clear()
    run(settings, network)
    created = [json.loads(r.content) for r in received if str(r.url) == "https://mail.example.com/api/v1/contacts"]
    assert sorted(c["email"] for c in created) == ["known@example.com", "yes@example.com"]
    assert created[0]["consent"]["source"].startswith("Ticked 'Send me the newsletter'")
    assert any("/lists/lst_news/members" in str(r.url) for r in received)  # the existing contact
    assert all(r.headers["Authorization"] == "Bearer ms_key" for r in received)
