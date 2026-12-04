"""
Timekeeper ·
server/studioapps/timekeeper/config.py

Runtime configuration.

Every setting has a working default so `docker run` needs no environment variables. Override
with TIMEKEEPER_* variables where needed.

Data layout (the same for self-hosted and hosted installs):

    <data>/secret.key                       encrypts stored passwords and keys
    <data>/<account>/timekeeper/timekeeper.db     one SQLite file per account (organisation)
    <data>/<account>/timekeeper/backups/

A self-hosted install has one account, called `main` unless set otherwise. A hosted install
serves many: the account comes from the address (mycompany.getstudioapps.com → mycompany).

Behind StudioHub (STUDIO_HUB=on) the hub says which account each request is for, and the data
folder is the hub's: each account's database is in the hub's account folder
(`/data/<account>/timekeeper/`), and what belongs to the install rather than any one account
(the secret key) is in `/data/_apps/timekeeper/`. StudioHub sets the STUDIO_* variables.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# In a source checkout the built web app sits at web/dist; the Docker image copies it to /app/web.
_REPO_WEB = Path(__file__).resolve().parents[3] / "web" / "dist"
APP_FOLDER = "timekeeper"


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path
    """Holds every account's database, the secret key and backups. A volume in Docker."""

    base_url: str = "http://localhost:8080"
    """Public address of a self-hosted install, set by the installer. Hosted installs work it out
    per account from `hosted_domain` and `base_path`."""

    web_dir: Path = field(default=_REPO_WEB)
    """The built web app (`web/dist`)."""

    account: str = "main"
    """The one account of a self-hosted install."""

    hosted: bool = False
    """One install serving many accounts, each at <account>.<hosted_domain><base_path>."""

    hosted_domain: str = "getstudioapps.com"

    base_path: str = ""
    """Where the app lives under its address: "" for its own domain, "/timekeeper" on hosted."""

    hub: bool = False
    """Behind StudioHub: it signs people in and names the account on every request (hub.py)."""

    gateway_ips: tuple[str, ...] = ()
    """Behind StudioHub: the gateway's addresses, the only ones whose X-Studio-* headers count."""

    hub_url: str = ""
    """Behind StudioHub: its internal address, for its keys and its list of people."""

    app_credential: str = ""
    """Behind StudioHub: this install's credential for the hub's API."""

    worker: bool = True
    """Run the background worker (emails, reminders, calendar refreshes). Tests turn it off and
    run it by hand."""

    @property
    def secure_cookies(self) -> bool:
        return self.base_url.startswith("https://") or self.hosted

    @property
    def install_dir(self) -> Path:
        """What belongs to the install, not to an account: the secret key."""
        return self.data_dir / "_apps" / APP_FOLDER if self.hub else self.data_dir

    @property
    def secret_path(self) -> Path:
        return self.install_dir / "secret.key"

    def account_dir(self, account: str) -> Path:
        return self.data_dir / account / APP_FOLDER

    def database_path(self, account: str) -> Path:
        return self.account_dir(account) / "timekeeper.db"

    def backup_dir(self, account: str) -> Path:
        return self.account_dir(account) / "backups"

    def public_url(self, account: str) -> str:
        """The address people use for this account, with no trailing slash."""
        if self.hub:
            # StudioHub gives the whole address, path included; on a hosted hub it holds
            # {account} (https://{account}.getstudioapps.com/timekeeper).
            address = self.base_url.replace("{account}", account)
            return address if address.endswith(self.base_path) else address + self.base_path
        if self.hosted:
            return f"https://{account}.{self.hosted_domain}{self.base_path}"
        return self.base_url + self.base_path

    @classmethod
    def from_env(cls) -> Settings:
        hub = _flag("STUDIO_HUB")
        hosted = _flag("TIMEKEEPER_HOSTED") and not hub
        default_path = "/timekeeper" if hosted or hub else ""
        base_path = os.environ.get("STUDIO_BASE_PATH" if hub else "TIMEKEEPER_BASE_PATH", default_path)
        base_path = base_path.strip().rstrip("/")
        if base_path and not base_path.startswith("/"):
            base_path = "/" + base_path
        return cls(
            data_dir=Path(os.environ.get("TIMEKEEPER_DATA_DIR", "./data")).resolve(),
            base_url=os.environ.get("TIMEKEEPER_BASE_URL", "http://localhost:8080").rstrip("/"),
            web_dir=Path(os.environ.get("TIMEKEEPER_WEB_DIR", str(_REPO_WEB))).resolve(),
            account=os.environ.get("TIMEKEEPER_ACCOUNT", "main").strip().lower() or "main",
            hosted=hosted,
            hosted_domain=os.environ.get("TIMEKEEPER_HOSTED_DOMAIN", "getstudioapps.com").strip().lower(),
            base_path=base_path,
            hub=hub,
            gateway_ips=tuple(ip.strip() for ip in os.environ.get("STUDIO_GATEWAY_IPS", "").split(",") if ip.strip()),
            hub_url=os.environ.get("STUDIO_HUB_URL", "").strip().rstrip("/"),
            app_credential=os.environ.get("STUDIO_APP_CREDENTIAL", "").strip(),
            worker=os.environ.get("TIMEKEEPER_WORKER", "1").strip() != "0",
        )
