"""
BookingStudio ·
server/bookingstudio/config.py

Runtime configuration.

Every setting has a working default so `docker run` needs no environment variables. Override
with BOOKINGSTUDIO_* variables where needed.

Data layout (the same for self-hosted and hosted installs):

    <data>/secret.key                       encrypts stored passwords and keys
    <data>/<account>/booking/booking.db     one SQLite file per account (organisation)
    <data>/<account>/booking/backups/

A self-hosted install has one account, called `main` unless set otherwise. A hosted install
serves many: the account comes from the address (mycompany.getstudioapps.com → mycompany).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# In a source checkout the built web app sits at web/dist; the Docker image copies it to /app/web.
_REPO_WEB = Path(__file__).resolve().parents[2] / "web" / "dist"
APP_FOLDER = "booking"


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
    """Where the app lives under its address: "" for its own domain, "/booking" on hosted."""

    worker: bool = True
    """Run the background worker (emails, reminders, calendar refreshes). Tests turn it off and
    run it by hand."""

    @property
    def secure_cookies(self) -> bool:
        return self.base_url.startswith("https://") or self.hosted

    @property
    def secret_path(self) -> Path:
        return self.data_dir / "secret.key"

    def account_dir(self, account: str) -> Path:
        return self.data_dir / account / APP_FOLDER

    def database_path(self, account: str) -> Path:
        return self.account_dir(account) / "booking.db"

    def backup_dir(self, account: str) -> Path:
        return self.account_dir(account) / "backups"

    def public_url(self, account: str) -> str:
        """The address people use for this account, with no trailing slash."""
        if self.hosted:
            return f"https://{account}.{self.hosted_domain}{self.base_path}"
        return self.base_url + self.base_path

    @classmethod
    def from_env(cls) -> Settings:
        hosted = _flag("BOOKINGSTUDIO_HOSTED")
        base_path = os.environ.get("BOOKINGSTUDIO_BASE_PATH", "/booking" if hosted else "").strip().rstrip("/")
        if base_path and not base_path.startswith("/"):
            base_path = "/" + base_path
        return cls(
            data_dir=Path(os.environ.get("BOOKINGSTUDIO_DATA_DIR", "./data")).resolve(),
            base_url=os.environ.get("BOOKINGSTUDIO_BASE_URL", "http://localhost:8080").rstrip("/"),
            web_dir=Path(os.environ.get("BOOKINGSTUDIO_WEB_DIR", str(_REPO_WEB))).resolve(),
            account=os.environ.get("BOOKINGSTUDIO_ACCOUNT", "main").strip().lower() or "main",
            hosted=hosted,
            hosted_domain=os.environ.get("BOOKINGSTUDIO_HOSTED_DOMAIN", "getstudioapps.com").strip().lower(),
            base_path=base_path,
            worker=os.environ.get("BOOKINGSTUDIO_WORKER", "1").strip() != "0",
        )
