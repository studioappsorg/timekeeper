"""
Timekeeper ·
server/tests/conftest.py

Test fixtures: settings with a temporary data folder, a stand-in SMTP server that keeps what
it's sent, a test client, and a signed-in owner.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from collections.abc import Iterator
from email.message import EmailMessage
from pathlib import Path
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient

from studioapps.timekeeper import mail, tenancy
from studioapps.timekeeper.app import create_app
from studioapps.timekeeper.config import Settings

PASSWORD = "correct horse battery"
SMTP = {
    "host": "smtp.example.com",
    "port": 587,
    "security": "starttls",
    "username": "studio@example.com",
    "password": "s3cret-pass",
    "from_address": "bookings@example.com",
    "from_name": "Example Studio",
}


class FakeSMTP:
    """Stands in for smtplib.SMTP and SMTP_SSL, keeping every message it's given."""

    sent: ClassVar[list[EmailMessage]] = []
    fail = False

    def __init__(self, host: str, port: int, **_: Any) -> None:
        pass

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *_: Any) -> None:
        pass

    def ehlo(self) -> None:
        pass

    def starttls(self, **_: Any) -> None:
        pass

    def login(self, user: str, password: str) -> None:
        pass

    def send_message(self, message: EmailMessage) -> None:
        if FakeSMTP.fail:
            import smtplib

            raise smtplib.SMTPException("refused for the test")
        FakeSMTP.sent.append(message)


def body_of(message: EmailMessage) -> str:
    part = message.get_body(("plain",))
    assert part is not None
    return str(part.get_content())


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.sent = []
    FakeSMTP.fail = False
    monkeypatch.setattr(mail, "SMTP", FakeSMTP)
    monkeypatch.setattr(mail, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    tenancy.forget_migrations()
    return Settings(data_dir=tmp_path / "data", base_url="http://booking.test", worker=False)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app, base_url="http://booking.test") as test_client:  # runs startup (migrations)
        yield test_client


def sign_up(client: TestClient, email: str = "owner@example.com", zone: str = "Australia/Perth") -> dict[str, str]:
    """Create the owner; returns headers carrying the CSRF token."""
    response = client.post(
        "/api/v1/auth/setup",
        json={
            "name": "Olive Owner",
            "email": email,
            "password": PASSWORD,
            "organisation": "Example Studio",
            "time_zone": zone,
        },
    )
    assert response.status_code == 200, response.text
    return {"X-CSRF-Token": response.json()["csrf_token"]}


@pytest.fixture
def owner(client: TestClient) -> dict[str, str]:
    return sign_up(client)


@pytest.fixture
def with_email(client: TestClient, owner: dict[str, str]) -> dict[str, str]:
    response = client.put("/api/v1/email", json=SMTP, headers=owner)
    assert response.status_code == 200, response.text
    return owner


def log_in(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    client.cookies.clear()
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"X-CSRF-Token": response.json()["csrf_token"]}
