"""
Timekeeper ·
server/tests/live/test_studiohub_live.py

Timekeeper behind a real StudioHub and a real Caddy 2.10: the gateway signs people in and
names the account, the hub's job runner provisions the account and pushes people with signed
calls, customers book with nobody signed in, and forged headers never arrive.

Needs a Python with StudioHub installed (STUDIOHUB_PYTHON, e.g. the venv of a studio_hub checkout's
server/) and a Caddy 2.10+ binary (TIMEKEEPER_CADDY); skipped otherwise:

    STUDIOHUB_PYTHON=../studio_hub/.venv/bin/python TIMEKEEPER_CADDY=$(which caddy) pytest tests/live

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

HUB_PYTHON = os.environ.get("STUDIOHUB_PYTHON", "")
CADDY = os.environ.get("TIMEKEEPER_CADDY", "")
pytestmark = pytest.mark.skipif(not (HUB_PYTHON and CADDY), reason="needs STUDIOHUB_PYTHON and TIMEKEEPER_CADDY")

WEB = Path(__file__).resolve().parents[3] / "web" / "dist"
OWNER = {
    "business_name": "Acme Clinic",
    "username": "acme-clinic",
    "name": "Ada Owner",
    "email": "ada@example.com",
    "password": "correct horse battery",
}
PAGE = {"Accept": "text/html"}
FORGED = {"X-Studio-User": "usr_FORGED", "X-Studio-Role": "owner", "X-Studio-Account": "someone-else"}
"""Headers a browser might send to pretend; Caddy drops them, and the hub sends the real ones."""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait(url: str) -> None:
    for _ in range(150):
        try:
            httpx.get(url, timeout=0.5)
            return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise RuntimeError(f"{url} never came up")


@pytest.fixture(scope="module")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    from studioapps.timekeeper.hub import MANIFEST

    tmp = tmp_path_factory.mktemp("live")
    hub_port, app_port, gate_port = _free_port(), _free_port(), _free_port()
    gate = f"http://127.0.0.1:{gate_port}"
    hub_env = {**os.environ, "STUDIOHUB_DATA_DIR": str(tmp / "hub"), "STUDIOHUB_BASE_URL": gate}
    hub_cli = [HUB_PYTHON, "-m", "studiohub.cli"]
    procs = [subprocess.Popen([*hub_cli, "serve", "--port", str(hub_port)], env=hub_env, stderr=subprocess.DEVNULL)]
    try:
        _wait(f"http://127.0.0.1:{hub_port}/_hub/health")
        httpx.post(f"http://127.0.0.1:{hub_port}/_hub/setup", json=OWNER).raise_for_status()
        manifest = tmp / "manifest.json"
        manifest.write_text(json.dumps(MANIFEST))
        credential = tmp / "credential"
        subprocess.run(
            [*hub_cli, "register-app", "--manifest", str(manifest), "--upstream", f"http://127.0.0.1:{app_port}",
             "--all", "--credential-file", str(credential)],
            env=hub_env, check=True, capture_output=True,
        )  # fmt: skip
        app_env = {
            **os.environ,
            "STUDIO_HUB": "on",
            "STUDIO_BASE_PATH": "/timekeeper",
            "STUDIO_GATEWAY_IPS": "127.0.0.1",
            "STUDIO_HUB_URL": f"http://127.0.0.1:{hub_port}",
            "STUDIO_APP_CREDENTIAL": credential.read_text().strip(),
            "TIMEKEEPER_BASE_URL": f"{gate}/timekeeper",
            "TIMEKEEPER_DATA_DIR": str(tmp / "hub" / "accounts"),
            "TIMEKEEPER_WEB_DIR": str(WEB),
        }
        procs.append(
            subprocess.Popen(
                [sys.executable, "-m", "studioapps.timekeeper.cli", "serve", "--port", str(app_port)],
                env=app_env,
                stderr=subprocess.DEVNULL,
            )
        )
        _wait(f"http://127.0.0.1:{app_port}/_studio/health")
        generated = subprocess.run(
            [*hub_cli, "caddyfile", "--site", f":{gate_port}", "--hub", f"127.0.0.1:{hub_port}"],
            env=hub_env, check=True, capture_output=True, text=True,
        ).stdout  # fmt: skip
        caddyfile = tmp / "Caddyfile"
        caddyfile.write_text("{\n\tadmin off\n}\n" + generated)
        procs.append(
            subprocess.Popen(
                [CADDY, "run", "--config", str(caddyfile), "--adapter", "caddyfile"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )
        _wait(f"{gate}/_hub/health")
        yield {"gate": gate, "data": tmp / "hub" / "accounts", "app": f"http://127.0.0.1:{app_port}"}
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            proc.wait(timeout=10)


def _signed_in(gate: str) -> tuple[httpx.Client, str]:
    client = httpx.Client(base_url=gate, follow_redirects=False)
    response = client.post("/_hub/login", json={"email": OWNER["email"], "password": OWNER["password"]})
    response.raise_for_status()
    return client, str(response.json()["csrf_token"])


def _until(check: Any, what: str) -> None:
    # The hub's jobs run in the background; a busy CI runner can take a while to get to them.
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.2)
    raise AssertionError(what)


def test_the_hub_provisions_the_account(stack: dict[str, Any]) -> None:
    """The hub's job runner calls /_studio/…/provision, signed with its key: the account's
    database appears in its folder, with the hub's id for it."""
    database = stack["data"] / "acme-clinic" / "timekeeper" / "timekeeper.db"
    _until(database.exists, "the hub never provisioned the account")


def test_signed_in_through_the_gateway(stack: dict[str, Any]) -> None:
    owner, csrf = _signed_in(stack["gate"])
    me = owner.get("/_hub/session").json()["user"]
    owner.put(f"/_hub/users/{me['id']}/apps/timekeeper", json={"role": "owner"},
              headers={"X-CSRF-Token": csrf}).raise_for_status()  # fmt: skip

    status = owner.get("/timekeeper/api/v1/auth/status", headers=FORGED).json()
    assert status["hub"] and status["account"] == "acme-clinic"
    assert status["user"]["user"]["email"] == OWNER["email"] and status["user"]["user"]["role"] == "owner"
    assert status["user"]["csrf_token"] == csrf  # the hub's token is the app's

    page = owner.get("/timekeeper/bookings", headers=PAGE)
    assert page.status_code == 200 and '<script src="/_hub/bar.js" defer>' in page.text

    # A booking type, with the hub's security token; the gateway refuses one without it.
    body = {"name": "Consultation", "duration": 30, "location_kind": "phone"}
    assert owner.post("/timekeeper/api/v1/types", json=body).status_code == 403
    made = owner.post("/timekeeper/api/v1/types", json=body, headers={"X-CSRF-Token": csrf})
    assert made.status_code == 201, made.text
    owner.patch("/timekeeper/api/v1/me", json={"slug": "ada", "time_zone": "UTC"}, headers={"X-CSRF-Token": csrf})


def test_customers_need_no_sign_in(stack: dict[str, Any]) -> None:
    anon = httpx.Client(base_url=stack["gate"], follow_redirects=False)
    page = anon.get("/timekeeper/book/ada/consultation", headers=PAGE)
    assert page.status_code == 200 and "/_hub/bar.js" not in page.text
    assert anon.get("/timekeeper/app.js").status_code == 200
    assert anon.get("/timekeeper/styles.css").status_code == 200
    today = time.strftime("%Y-%m-%d")
    later = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 14 * 86400))
    slots = anon.get(f"/timekeeper/api/v1/public/users/ada/types/consultation/slots?start={today}&end={later}").json()
    start = next(iter(slots["days"].values()))[0]
    booked = anon.post(
        "/timekeeper/api/v1/public/users/ada/types/consultation/book",
        json={"start": start, "name": "Cara Customer", "email": "cara@example.com", "time_zone": "UTC"},
        headers=FORGED,
    )
    assert booked.status_code == 201, booked.text
    assert anon.get(f"/timekeeper/manage/{booked.json()['token']}", headers=PAGE).status_code == 200
    # The team's pages are not public, even ones whose names start like /book.
    assert anon.get("/timekeeper/bookings", headers=PAGE).status_code == 302
    assert anon.get("/timekeeper/api/v1/bookings").status_code == 401


def test_the_hubs_own_calls_are_never_reachable_through_the_gateway(stack: dict[str, Any]) -> None:
    anon = httpx.Client(base_url=stack["gate"])
    assert anon.get("/timekeeper/_studio/manifest").status_code == 404


@pytest.mark.skipif(not os.environ.get("PLAYWRIGHT_CHROMIUM"), reason="needs PLAYWRIGHT_CHROMIUM")
def test_in_a_browser(stack: dict[str, Any], tmp_path: Path) -> None:
    """Signed in through the hub, the team's week view loads with StudioHub's bar; a customer's
    booking page loads with nobody signed in. No script errors on either."""
    from playwright.sync_api import sync_playwright

    shots = Path(os.environ.get("TIMEKEEPER_SHOTS", str(tmp_path)))
    shots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ["PLAYWRIGHT_CHROMIUM"])
        errors: list[str] = []
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        signed = context.request.post(
            f"{stack['gate']}/_hub/login", data={"email": OWNER["email"], "password": OWNER["password"]}
        )
        assert signed.ok, signed.text()
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{stack['gate']}/timekeeper/bookings")
        page.wait_for_selector(".app-bar")
        assert page.locator(".brand").first.inner_text().strip().endswith("Timekeeper")
        assert page.get_by_text("Log out").count() == 0  # the hub signs people out
        page.screenshot(path=str(shots / "hub-team.png"))
        customer = browser.new_page(viewport={"width": 1280, "height": 800})
        customer.on("pageerror", lambda e: errors.append(str(e)))
        customer.goto(f"{stack['gate']}/timekeeper/book/ada/consultation")
        customer.wait_for_load_state("networkidle")
        assert "Consultation" in customer.content()
        customer.screenshot(path=str(shots / "hub-customer.png"))
        browser.close()
    assert errors == []
