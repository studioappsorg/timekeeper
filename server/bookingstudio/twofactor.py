"""
BookingStudio ·
server/bookingstudio/twofactor.py

Two-factor login: after the password, a 6-digit code sent to the login's email address.

A person can turn it on for themselves (My account), and the owner can require it for everyone.
Codes last 10 minutes and allow 5 tries; a new one can be sent after 30 seconds, up to 5 times.
"Don't ask again on this device" skips the code for 30 days. Codes go out through the account's
email settings (Settings → Email).

Locked out (lost mailbox, email broken)? On the server: `bookingstudio two-factor-off EMAIL`.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from . import mail, store
from .config import Settings
from .db import transaction
from .errors import ProblemError

CODE_LIFETIME = timedelta(minutes=10)
MAX_ATTEMPTS = 5
MAX_SENDS = 5
RESEND_AFTER = timedelta(seconds=30)
TRUST_LIFETIME = timedelta(days=30)
TRUST_COOKIE = "bs_trusted"
REQUIRE_KEY = "require_two_factor"


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _code_hash(challenge: str, code: str) -> str:
    return _hash(f"{challenge}:{code}")


def required_by_owner(conn: sqlite3.Connection) -> bool:
    return bool(store.get(conn, REQUIRE_KEY, False))


def required_for(conn: sqlite3.Connection, user_id: str) -> bool:
    """Whether this person needs a code: they turned it on, or the owner requires it."""
    row = conn.execute("SELECT two_factor FROM users WHERE id = ?", (user_id,)).fetchone()
    return bool(row and row[0]) or required_by_owner(conn)


def mask(email: str) -> str:
    """ "gavin@example.com" -> "g•••n@example.com"."""
    name, _, domain = email.partition("@")
    shown = name[0] + "•••" + name[-1] if len(name) > 2 else name[:1] + "•••"
    return f"{shown}@{domain}"


def _send(conn: sqlite3.Connection, settings: Settings, email: str, code: str, purpose: str) -> None:
    why = (
        "Someone (hopefully you) entered your password to log in to BookingStudio."
        if purpose == "login"
        else "You asked to turn on two-factor login for BookingStudio."
    )
    mail.send(
        conn,
        settings,
        email,
        f"{code} is your BookingStudio code",
        (
            f"Your code is: {code}\n\n{why} The code works for 10 minutes.\n\n"
            "If this wasn't you, change your password: whoever tried knows it."
        ),
    )


def start(settings: Settings, conn: sqlite3.Connection, user: sqlite3.Row, purpose: str = "login") -> str:
    """Make a challenge, email its code, and return the challenge token (for the browser to
    send back with the code). Not inside a transaction: the email is sent after saving."""
    if not mail.configured(conn):
        raise ProblemError(
            409,
            "email-not-set-up",
            "Email isn't set up",
            "Two-factor login sends codes by email. Set up email in Settings → Email first.",
        )
    token = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(10**6):06d}"
    moment = _now()
    with transaction(conn):
        conn.execute("DELETE FROM login_challenges WHERE expires_at < ?", (_iso(moment),))
        conn.execute(
            "INSERT INTO login_challenges (id_hash, user_id, purpose, code_hash, created_at, sent_at,"
            " expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                _hash(token),
                user["id"],
                purpose,
                _code_hash(token, code),
                _iso(moment),
                _iso(moment),
                _iso(moment + CODE_LIFETIME),
            ),
        )
    _send(conn, settings, user["email"], code, purpose)
    return token


def _load(conn: sqlite3.Connection, token: str, purpose: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM login_challenges WHERE id_hash = ? AND purpose = ?", (_hash(token), purpose)
    ).fetchone()
    if row is None or datetime.fromisoformat(row["expires_at"]) < _now():
        raise ProblemError(410, "code-expired", "That code has expired", "Log in again to get a new code.")
    if row["attempts"] >= MAX_ATTEMPTS:
        raise ProblemError(429, "too-many-tries", "Too many tries", "Log in again to get a new code.")
    found: sqlite3.Row = row
    return found


def resend(settings: Settings, conn: sqlite3.Connection, token: str, purpose: str = "login") -> None:
    """Send a fresh code for the same challenge (the old one stops working). Not inside a
    transaction."""
    row = _load(conn, token, purpose)
    moment = _now()
    if datetime.fromisoformat(row["sent_at"]) > moment - RESEND_AFTER:
        raise ProblemError(429, "wait", "Just a moment", "Wait 30 seconds before asking for another code.")
    if row["sends"] >= MAX_SENDS:
        raise ProblemError(429, "too-many-codes", "Too many codes", "Log in again to start over.")
    user = conn.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
    if not mail.configured(conn):
        raise ProblemError(409, "email-not-set-up", "Email isn't set up", None)
    code = f"{secrets.randbelow(10**6):06d}"
    with transaction(conn):
        conn.execute(
            "UPDATE login_challenges SET code_hash = ?, sends = sends + 1, attempts = 0, sent_at = ?,"
            " expires_at = ? WHERE id_hash = ?",
            (_code_hash(token, code), _iso(moment), _iso(moment + CODE_LIFETIME), row["id_hash"]),
        )
    _send(conn, settings, user["email"], code, purpose)


def check(conn: sqlite3.Connection, token: str, code: str, purpose: str = "login") -> str | None:
    """The user id if the code is right (the challenge is then used up), else None (a try is
    counted). Runs inside a write transaction."""
    row = _load(conn, token, purpose)
    cleaned = "".join(ch for ch in code if ch.isdigit())
    if hmac.compare_digest(row["code_hash"], _code_hash(token, cleaned)):
        conn.execute("DELETE FROM login_challenges WHERE id_hash = ?", (row["id_hash"],))
        return str(row["user_id"])
    conn.execute("UPDATE login_challenges SET attempts = attempts + 1 WHERE id_hash = ?", (row["id_hash"],))
    return None


def trust(conn: sqlite3.Connection, user_id: str) -> str:
    """Remember this device for 30 days; returns the cookie value."""
    token = secrets.token_urlsafe(32)
    moment = _now()
    conn.execute("DELETE FROM trusted_devices WHERE expires_at < ?", (_iso(moment),))
    conn.execute(
        "INSERT INTO trusted_devices (token_hash, user_id, created_at, expires_at, last_used_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (_hash(token), user_id, _iso(moment), _iso(moment + TRUST_LIFETIME), _iso(moment)),
    )
    return token


def trusted(conn: sqlite3.Connection, user_id: str, token: str | None) -> bool:
    if not token:
        return False
    row = conn.execute(
        "SELECT expires_at FROM trusted_devices WHERE token_hash = ? AND user_id = ?", (_hash(token), user_id)
    ).fetchone()
    if row is None or datetime.fromisoformat(row["expires_at"]) < _now():
        return False
    conn.execute("UPDATE trusted_devices SET last_used_at = ? WHERE token_hash = ?", (_iso(_now()), _hash(token)))
    return True


def forget_devices(conn: sqlite3.Connection, user_id: str) -> int:
    return conn.execute("DELETE FROM trusted_devices WHERE user_id = ?", (user_id,)).rowcount


def summary(conn: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT two_factor FROM users WHERE id = ?", (user_id,)).fetchone()
    devices = conn.execute(
        "SELECT COUNT(*) FROM trusted_devices WHERE user_id = ? AND expires_at > ?", (user_id, _iso(_now()))
    ).fetchone()[0]
    return {
        "on": bool(row and row["two_factor"]),
        "required": required_by_owner(conn),
        "trusted_devices": devices,
        "can_send": mail.configured(conn),
    }
