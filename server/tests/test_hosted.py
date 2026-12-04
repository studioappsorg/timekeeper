"""
Timekeeper ·
server/tests/test_hosted.py

Tests (1.0): one hosted install serving many accounts. Each account is its own folder and
database, found from the address (mycompany.getstudioapps.com/timekeeper); accounts can't see each
other; addresses outside /timekeeper go to it; and accounts are made from the command line (or by
StudioHub), never by visitors.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studioapps.timekeeper import cli, tenancy
from studioapps.timekeeper.app import create_app
from studioapps.timekeeper.config import Settings

from .conftest import PASSWORD


@pytest.fixture
def hosted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    tenancy.forget_migrations()
    data = tmp_path / "data"
    monkeypatch.setenv("TIMEKEEPER_DATA_DIR", str(data))
    monkeypatch.setenv("TIMEKEEPER_HOSTED", "1")
    settings = Settings.from_env()
    assert settings.base_path == "/timekeeper" and settings.hosted
    return Settings(
        data_dir=data, hosted=True, base_path="/timekeeper", hosted_domain="getstudioapps.com", worker=False
    )


def make(name: str, email: str, capsys: pytest.CaptureFixture[str]) -> str:
    assert cli.main(["account", "create", name, "--owner-email", email, "--owner-name", "Owner", "--title", name]) == 0
    out = capsys.readouterr().out
    return out.split("Password: ")[1].strip()


def client_for(settings: Settings, account: str) -> Iterator[TestClient]:
    with TestClient(create_app(settings), base_url=f"https://{account}.getstudioapps.com") as client:
        yield client


def test_accounts_are_separate(hosted: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    acme = make("acme", "owner@acme.example.com", capsys)
    make("zenith", "owner@zenith.example.com", capsys)
    assert tenancy.all_accounts(hosted) == ["acme", "zenith"]
    assert hosted.database_path("acme") == hosted.data_dir / "acme" / "timekeeper" / "timekeeper.db"

    for client in client_for(hosted, "acme"):
        status = client.get("/timekeeper/api/v1/auth/status").json()
        assert status["account"] == "acme" and status["setup_required"] is False and status["hosted"] is True
        login = client.post("/timekeeper/api/v1/auth/login", json={"email": "owner@acme.example.com", "password": acme})
        assert login.status_code == 200
        cookie = login.headers["set-cookie"]
        assert "Path=/timekeeper" in cookie and "Secure" in cookie
        wrong = client.post(
            "/timekeeper/api/v1/auth/login", json={"email": "owner@zenith.example.com", "password": acme}
        )
        assert wrong.status_code == 401  # zenith's owner doesn't exist in acme
        # Links in emails and feeds point at the account's own address.
        feed = client.get("/timekeeper/api/v1/calendars/feed").json()["url"]
        assert feed.startswith("https://acme.getstudioapps.com/timekeeper/api/v1/feeds/")

    for client in client_for(hosted, "nobody"):
        assert client.get("/timekeeper/api/v1/auth/status").status_code == 404
        assert client.post(
            "/timekeeper/api/v1/auth/setup", json={"name": "X", "email": "x@example.com", "password": PASSWORD}
        ).status_code == 404  # fmt: skip


def test_no_setup_on_hosted(hosted: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    make("acme", "owner@acme.example.com", capsys)
    for client in client_for(hosted, "acme"):
        response = client.post(
            "/timekeeper/api/v1/auth/setup", json={"name": "X", "email": "x@example.com", "password": PASSWORD}
        )
        assert response.status_code == 403


def test_the_web_app_knows_where_it_lives(hosted: Settings, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><html><head><title>x</title></head><body></body></html>")
    settings = Settings(data_dir=hosted.data_dir, hosted=True, base_path="/timekeeper", web_dir=web, worker=False)
    make("acme", "owner@acme.example.com", capsys)
    for client in client_for(settings, "acme"):
        page = client.get("/timekeeper/bookings")
        assert '<base href="/timekeeper/">' in page.text and 'window.__BASE__="/timekeeper"' in page.text
        outside = client.get("/somewhere", follow_redirects=False)
        assert outside.status_code == 307 and outside.headers["location"] == "/timekeeper/"
        assert client.get("/api/v1/health").status_code == 200  # monitors can always reach it


def test_deleting_an_account(hosted: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    make("acme", "owner@acme.example.com", capsys)
    assert cli.main(["account", "delete", "acme"]) == 1  # needs --confirm
    assert cli.main(["account", "delete", "acme", "--confirm", "acme"]) == 0
    assert tenancy.all_accounts(hosted) == []
    assert not (hosted.data_dir / "acme").exists()


def test_account_names_are_address_safe(hosted: Settings, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["account", "create", "Bad Name!", "--owner-email", "x@example.com"]) == 1
    assert tenancy.from_host(hosted, "acme.getstudioapps.com:443") == "acme"
    assert tenancy.from_host(hosted, "evil.example.com") is None
    assert tenancy.from_host(hosted, "a.b.getstudioapps.com") is None


def test_hosted_refuses_private_addresses(hosted: Settings) -> None:
    from studioapps.timekeeper import netguard
    from studioapps.timekeeper.errors import ProblemError

    for url in (
        "http://127.0.0.1:8080/hook",
        "http://localhost/x",
        "http://10.0.0.5/cal.ics",
        "http://169.254.169.254/",
    ):
        with pytest.raises(ProblemError):
            netguard.check(hosted, url)
    netguard.check(Settings(data_dir=hosted.data_dir), "http://192.168.1.10/cal.ics")  # fine when self-hosted
