"""
Bookings ·
server/studioapps/bookings/config.py

Runtime configuration.

Every setting has a working default so `docker run` needs no environment variables. Override
with BOOKINGS_* variables where needed.

Data layout (the same for self-hosted and hosted installs):

    <data>/secret.key                       encrypts stored passwords and keys
    <data>/<account>/bookings/bookings.db     one SQLite file per account (organisation)
    <data>/<account>/bookings/backups/

A self-hosted install has one account, called `main` unless set otherwise. A hosted install
serves many: the account comes from the address (mycompany.getstudioapps.com → mycompany).

Behind StudioHub (STUDIO_HUB=on) the hub says which account each request is for, and the data
folder is the hub's: each account's database is in the hub's account folder
(`/data/<account>/bookings/`), and what belongs to the install rather than any one account
(the secret key) is in `/data/_apps/bookings/`. StudioHub sets the STUDIO_* variables.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

# In a source checkout the built web app sits at web/dist; the Docker image copies it to /app/web.
_REPO_WEB = Path(__file__).resolve().parents[3] / "web" / "dist"
APP_FOLDER = "bookings"
OLD_FOLDER = "timekeeper"
"""Bookings was called Timekeeper until 0.17.0; its folders are moved on start (move_old_folders)."""


def _env(name: str, default: str = "") -> str:
    """BOOKINGS_<name>, or for one more release the old TIMEKEEPER_<name>."""
    value = os.environ.get(f"BOOKINGS_{name}")
    if value is None and (value := os.environ.get(f"TIMEKEEPER_{name}")) is not None:
        log.warning("TIMEKEEPER_%s is now BOOKINGS_%s; the old name stops working in the next release", name, name)
    return default if value is None else value


def _flag(name: str) -> bool:
    return _env(name).strip().lower() in ("1", "true", "yes", "on")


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
    """Where the app lives under its address: "" for its own domain, "/bookings" on hosted."""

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
        return self.account_dir(account) / "bookings.db"

    def move_old_folders(self) -> list[str]:
        """Move Timekeeper's folders to Bookings' names, once, when the app runs on its own.
        Returns the accounts moved.

        Behind StudioHub it does nothing: there each app's folders belong to that app's own
        server user, and the accounts' folders to the hub, so Bookings may not touch Timekeeper's.
        It never stops the app starting: a folder it can't move is left where it is, and logged."""
        if self.hub:
            return []
        moved = []
        try:
            found = sorted(self.data_dir.glob(f"*/{OLD_FOLDER}")) if self.data_dir.is_dir() else []
        except OSError as error:
            log.warning("Couldn't look for Timekeeper's folders in %s: %s", self.data_dir, error)
            return []
        for old in found:
            new = old.parent / APP_FOLDER
            try:
                if not old.is_dir() or new.exists() or old.parent.name == "_apps":
                    continue
                shutil.move(old, new)
                for suffix in ("", "-wal", "-shm"):
                    db = new / f"{OLD_FOLDER}.db{suffix}"
                    if db.exists():
                        db.rename(new / f"{APP_FOLDER}.db{suffix}")
            except OSError as error:
                log.warning("Couldn't move %s to %s (Timekeeper is now Bookings): %s", old, new, error)
                continue
            moved.append(old.parent.name)
            log.warning("Moved %s to %s (Timekeeper is now Bookings)", old, new)
        return moved

    def backup_dir(self, account: str) -> Path:
        return self.account_dir(account) / "backups"

    def public_url(self, account: str) -> str:
        """The address people use for this account, with no trailing slash."""
        if self.hub:
            # StudioHub gives the whole address, path included; on a hosted hub it holds
            # {account} (https://{account}.getstudioapps.com/bookings).
            address = self.base_url.replace("{account}", account)
            return address if address.endswith(self.base_path) else address + self.base_path
        if self.hosted:
            return f"https://{account}.{self.hosted_domain}{self.base_path}"
        return self.base_url + self.base_path

    @classmethod
    def from_env(cls) -> Settings:
        hub = os.environ.get("STUDIO_HUB", "").strip().lower() in ("1", "true", "yes", "on")
        hosted = _flag("HOSTED") and not hub
        default_path = "/bookings" if hosted or hub else ""
        base_path = os.environ.get("STUDIO_BASE_PATH", default_path) if hub else _env("BASE_PATH", default_path)
        base_path = base_path.strip().rstrip("/")
        if base_path and not base_path.startswith("/"):
            base_path = "/" + base_path
        return cls(
            data_dir=Path(_env("DATA_DIR", "./data")).resolve(),
            base_url=_env("BASE_URL", "http://localhost:8080").rstrip("/"),
            web_dir=Path(_env("WEB_DIR", str(_REPO_WEB))).resolve(),
            account=_env("ACCOUNT", "main").strip().lower() or "main",
            hosted=hosted,
            hosted_domain=_env("HOSTED_DOMAIN", "getstudioapps.com").strip().lower(),
            base_path=base_path,
            hub=hub,
            gateway_ips=tuple(ip.strip() for ip in os.environ.get("STUDIO_GATEWAY_IPS", "").split(",") if ip.strip()),
            hub_url=os.environ.get("STUDIO_HUB_URL", "").strip().rstrip("/"),
            app_credential=os.environ.get("STUDIO_APP_CREDENTIAL", "").strip(),
            worker=_env("WORKER", "1").strip() != "0",
        )
