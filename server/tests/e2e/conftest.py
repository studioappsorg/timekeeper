"""
Timekeeper ·
server/tests/e2e/conftest.py

Browser tests: the real web app (web/dist) against this server.

Run with `pytest -m e2e` after `npm run build` in web/. They need Playwright and a Chromium:
`pip install playwright && playwright install chromium` (or point PLAYWRIGHT_CHROMIUM at an
installed Chrome). Skipped when either is missing, so the ordinary test run doesn't need them.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import os
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from studioapps.timekeeper import tenancy
from studioapps.timekeeper.app import create_app
from studioapps.timekeeper.config import Settings

playwright_api = pytest.importorskip("playwright.sync_api")
uvicorn = pytest.importorskip("uvicorn")

WEB = Path(__file__).resolve().parents[3] / "web" / "dist"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    if not (WEB / "index.html").exists():
        pytest.skip("Build the web app first (npm run build in web/)")
    tenancy.forget_migrations()
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    settings = Settings(data_dir=tmp_path_factory.mktemp("data"), base_url=base, web_dir=WEB, worker=False)
    running = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=running.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            httpx.get(f"{base}/api/v1/health", timeout=1)
            break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield base
    running.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="session")
def browser() -> Iterator[Any]:
    with playwright_api.sync_playwright() as p:
        chrome = os.environ.get("PLAYWRIGHT_CHROMIUM")
        try:
            launched = (
                p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
            )
        except Exception as error:  # any launch failure means "no browser here"
            pytest.skip(f"No Chromium for Playwright: {error}")
        yield launched
        launched.close()


@pytest.fixture
def page(browser: Any, request: pytest.FixtureRequest) -> Iterator[Any]:
    context = browser.new_context(viewport={"width": 1280, "height": 900}, timezone_id="Europe/London")
    tab = context.new_page()
    errors: list[str] = []
    tab.on("pageerror", lambda e: errors.append(str(e)))
    yield tab
    failed = getattr(request.node, "rep_call", None)
    if failed is not None and failed.failed:
        Path("e2e-failures").mkdir(exist_ok=True)
        tab.screenshot(path=f"e2e-failures/{request.node.name}.png", full_page=True)
    context.close()
    assert errors == [], errors


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: Any) -> Iterator[None]:
    outcome = yield
    report = outcome.get_result()  # type: ignore[attr-defined]
    setattr(item, f"rep_{report.when}", report)
