"""
Timekeeper ·
server/tests/test_foundation.py

Tests (0.1–0.2): the account's database and its migrations, first-run setup, login and
logout, CSRF, the team and roles, password changes and resets, emailed two-factor codes,
and the health check.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from studioapps.timekeeper.config import Settings

from .conftest import PASSWORD, FakeSMTP, body_of, log_in, sign_up


def test_health(client: TestClient) -> None:
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_the_account_lives_in_its_own_folder(client: TestClient, settings: Settings) -> None:
    assert settings.database_path("main").exists()
    assert settings.database_path("main") == settings.data_dir / "main" / "timekeeper" / "timekeeper.db"


def test_setup_once_then_login(client: TestClient) -> None:
    status = client.get("/api/v1/auth/status").json()
    assert status["setup_required"] is True and status["user"] is None
    sign_up(client)
    again = client.post("/api/v1/auth/setup", json={"name": "X", "email": "x@example.com", "password": PASSWORD})
    assert again.status_code == 409
    me = client.get("/api/v1/auth/me").json()
    assert me["user"]["role"] == "owner"
    assert me["user"]["slug"] == "olive-owner"
    assert me["user"]["time_zone"] == "Australia/Perth"
    assert me["organisation"]["name"] == "Example Studio"

    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/auth/me").status_code == 401
    bad = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "nope nope nope"})
    assert bad.status_code == 401
    log_in(client, "Owner@Example.com")
    assert client.get("/api/v1/auth/me").status_code == 200


def test_weak_passwords_and_bad_zones(client: TestClient) -> None:
    short = client.post("/api/v1/auth/setup", json={"name": "A", "email": "a@example.com", "password": "short"})
    assert short.status_code == 422
    zone = client.post(
        "/api/v1/auth/setup",
        json={"name": "A", "email": "a@example.com", "password": PASSWORD, "time_zone": "Mars/Olympus"},
    )
    assert zone.json()["type"].endswith("bad-time-zone")


def test_changes_need_the_csrf_token(client: TestClient, owner: dict[str, str]) -> None:
    assert client.patch("/api/v1/me", json={"name": "New"}).status_code == 403
    assert client.patch("/api/v1/me", json={"name": "New"}, headers=owner).status_code == 200


def test_team_roles(client: TestClient, owner: dict[str, str]) -> None:
    added = client.post(
        "/api/v1/users",
        json={"name": "Sam Staff", "email": "sam@example.com", "password": PASSWORD},
        headers=owner,
    )
    assert added.status_code == 201
    sam = added.json()
    assert sam["role"] == "user" and sam["time_zone"] == "Australia/Perth"
    duplicate = client.post(
        "/api/v1/users", json={"name": "S", "email": "sam@example.com", "password": PASSWORD}, headers=owner
    )
    assert duplicate.status_code == 409

    staff = log_in(client, "sam@example.com")
    team = client.get("/api/v1/users").json()["data"]
    assert all("email" not in person for person in team)  # only the owner sees emails
    assert (
        client.post(
            "/api/v1/users", json={"name": "N", "email": "n@example.com", "password": PASSWORD}, headers=staff
        ).status_code
        == 403
    )
    assert client.put("/api/v1/organisation", json={"name": "Mine"}, headers=staff).status_code == 403

    owner = log_in(client, "owner@example.com")
    me_id = client.get("/api/v1/auth/me").json()["user"]["id"]
    last = client.patch(f"/api/v1/users/{me_id}", json={"role": "user"}, headers=owner)
    assert last.json()["type"].endswith("last-owner")
    off = client.patch(f"/api/v1/users/{sam['id']}", json={"active": False}, headers=owner)
    assert off.json()["active"] is False
    client.cookies.clear()
    assert client.post("/api/v1/auth/login", json={"email": "sam@example.com", "password": PASSWORD}).status_code == 401


def test_slug_and_profile(client: TestClient, owner: dict[str, str]) -> None:
    bad = client.patch("/api/v1/me", json={"slug": "Olive Owner!"}, headers=owner)
    assert bad.status_code == 422
    good = client.patch("/api/v1/me", json={"slug": "olive", "time_zone": "Europe/London"}, headers=owner)
    assert good.json()["slug"] == "olive" and good.json()["time_zone"] == "Europe/London"


def test_password_change_and_reset(client: TestClient, with_email: dict[str, str]) -> None:
    wrong = client.post(
        "/api/v1/auth/password",
        json={"current_password": "not it at all", "new_password": "another good one"},
        headers=with_email,
    )
    assert wrong.status_code == 422
    client.cookies.clear()
    asked = client.post("/api/v1/auth/password-reset", json={"email": "owner@example.com"})
    assert asked.status_code == 202
    nobody = client.post("/api/v1/auth/password-reset", json={"email": "nobody@example.com"})
    assert nobody.status_code == 202  # same answer either way
    assert len(FakeSMTP.sent) == 1
    token = re.search(r"token=([\w-]+)", body_of(FakeSMTP.sent[0]))
    assert token
    assert FakeSMTP.sent[0]["To"] == "owner@example.com"
    assert "http://booking.test/reset-password?token=" in body_of(FakeSMTP.sent[0])
    done = client.post(
        "/api/v1/auth/password-reset/finish",
        json={"token": token.group(1), "new_password": "a brand new one"},
    )
    assert done.status_code == 204
    again = client.post(
        "/api/v1/auth/password-reset/finish",
        json={"token": token.group(1), "new_password": "a brand new one"},
    )
    assert again.status_code == 410
    log_in(client, "owner@example.com", "a brand new one")


def test_two_factor_login(client: TestClient, with_email: dict[str, str]) -> None:
    started = client.post("/api/v1/auth/two-factor/start", headers=with_email).json()
    code = re.search(r"\b(\d{6})\b", body_of(FakeSMTP.sent[-1]))
    assert code
    confirmed = client.post(
        "/api/v1/auth/two-factor/confirm",
        json={"challenge": started["challenge"], "code": code.group(1)},
        headers=with_email,
    )
    assert confirmed.json()["on"] is True

    client.cookies.clear()
    first = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": PASSWORD}).json()
    assert "two_factor" in first and first["two_factor"]["sent_to"] == "o•••r@example.com"
    code = re.search(r"\b(\d{6})\b", body_of(FakeSMTP.sent[-1]))
    assert code
    wrong = client.post(
        "/api/v1/auth/login/code", json={"challenge": first["two_factor"]["challenge"], "code": "000000"}
    )
    assert wrong.status_code == 401
    right = client.post(
        "/api/v1/auth/login/code",
        json={"challenge": first["two_factor"]["challenge"], "code": code.group(1), "remember": True},
    )
    assert right.status_code == 200
    # Remembered: the next login on this browser skips the code.
    client.cookies.delete("tk_session")
    second = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": PASSWORD}).json()
    assert "csrf_token" in second


def test_owner_can_require_two_factor_only_with_email(client: TestClient, owner: dict[str, str]) -> None:
    no_email = client.put("/api/v1/auth/two-factor/requirement", json={"required": True}, headers=owner)
    assert no_email.status_code == 409


def test_audit_log_records_changes(client: TestClient, owner: dict[str, str]) -> None:
    client.put("/api/v1/organisation", json={"name": "Renamed", "time_zone": "Australia/Perth"}, headers=owner)
    actions = [row["action"] for row in client.get("/api/v1/audit").json()["data"]]
    page = client.get("/api/v1/audit?limit=1&offset=1").json()
    assert page["total"] == len(actions) and [r["action"] for r in page["data"]] == actions[1:2]
    assert "organisation.changed" in actions and "account.set_up" in actions


def test_a_source_checkout_finds_its_web_app() -> None:
    """From a checkout, the server serves web/dist at the top of the repository (and F5's
    watcher builds web/), however deep the package sits."""
    from studioapps.timekeeper import devweb
    from studioapps.timekeeper.config import _REPO_WEB

    root = Path(__file__).resolve().parents[2]
    assert root / "web" / "dist" == _REPO_WEB
    assert root / "web" == devweb._WEB and (devweb._WEB / "package.json").exists()


def test_only_customer_pages_can_be_framed(client: TestClient) -> None:
    """Booking pages may sit inside another website (embed.js); the team's pages may not, even
    the ones whose names start the same way."""
    for path in ("/book", "/book/", "/book/olive/consultation", "/manage/abc"):
        assert client.get(path).headers["content-security-policy"] == "frame-ancestors *", path
    for path in ("/bookings", "/bookings/bk_1", "/settings", "/"):
        assert client.get(path).headers["content-security-policy"] == "frame-ancestors 'self'", path
