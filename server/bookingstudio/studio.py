"""
BookingStudio ·
server/bookingstudio/studio.py

"Sign in with Studio": signing in through StudioHub, the Studio Apps sign-in service (Pocket ID
underneath), using OpenID Connect's authorisation-code flow with PKCE.

Access and role come only from the groups claim, as decided for StudioHub:

    bookingstudio-owners   → Owner
    bookingstudio-users    → Team member
    neither                → no access

The group names can be changed in Settings → Integrations. Someone signing in for the first time
is added to the team (with no password here); the groups decide their role on every sign-in, so
changes made in StudioHub take effect next time they sign in. Local passwords keep working
alongside, except on hosted installs.

On hosted installs the connection comes from BOOKINGSTUDIO_STUDIO_* settings, the same for every
account.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from . import secretbox, store
from .config import Settings
from .errors import ProblemError

SETTING = "studio"
STATE_COOKIE = "bs_studio"
STATE_LIFETIME = 600
TIMEOUT = 10.0
DEFAULT_OWNER_GROUP = "bookingstudio-owners"
DEFAULT_USER_GROUP = "bookingstudio-users"

_discovery: dict[str, tuple[float, dict[str, Any]]] = {}


def _env() -> dict[str, Any] | None:
    issuer = os.environ.get("BOOKINGSTUDIO_STUDIO_ISSUER", "").strip()
    if not issuer:
        return None
    return {
        "issuer": issuer.rstrip("/"),
        "client_id": os.environ.get("BOOKINGSTUDIO_STUDIO_CLIENT_ID", ""),
        "client_secret": os.environ.get("BOOKINGSTUDIO_STUDIO_CLIENT_SECRET", ""),
        "hub_url": os.environ.get("BOOKINGSTUDIO_STUDIO_HUB_URL", ""),
        "owner_group": os.environ.get("BOOKINGSTUDIO_STUDIO_OWNER_GROUP", DEFAULT_OWNER_GROUP),
        "user_group": os.environ.get("BOOKINGSTUDIO_STUDIO_USER_GROUP", DEFAULT_USER_GROUP),
        "from_environment": True,
    }


def config(conn: sqlite3.Connection, settings: Settings | None = None) -> dict[str, Any] | None:
    """The connection, with the client secret readable, or None when not set up."""
    found = _env()
    if found:
        return found
    saved = store.get(conn, SETTING)
    if not saved or not saved.get("issuer"):
        return None
    secret = ""
    if saved.get("client_secret") and settings is not None:
        secret = secretbox.decrypt(settings, saved["client_secret"]) or ""
    return {**saved, "client_secret": secret, "from_environment": False}


def public_config(conn: sqlite3.Connection) -> dict[str, Any]:
    """What the login screen needs to know (nothing secret)."""
    found = config(conn)
    if not found:
        return {"enabled": False}
    return {"enabled": True, "hub_url": found.get("hub_url") or ""}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def discover(issuer: str, transport: Any = None) -> dict[str, Any]:
    cached = _discovery.get(issuer)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            response = client.get(f"{issuer}/.well-known/openid-configuration")
    except httpx.HTTPError as error:
        raise ProblemError(502, "studio-unreachable", "Studio sign-in couldn't be reached", str(error)) from None
    if response.status_code != 200:
        raise ProblemError(502, "studio-unreachable", "Studio sign-in isn't answering properly", None)
    found: dict[str, Any] = response.json()
    _discovery[issuer] = (time.monotonic() + 3600, found)
    return found


def start(conn: sqlite3.Connection, settings: Settings, redirect_uri: str, transport: Any = None) -> tuple[str, str]:
    """Where to send the browser, and the value for the state cookie."""
    found = config(conn, settings)
    if found is None:
        raise ProblemError(404, "not-set-up", "Studio sign-in isn't set up", None)
    meta = discover(found["issuer"], transport)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    query = urlencode({
        "response_type": "code",
        "client_id": found["client_id"],
        "redirect_uri": redirect_uri,
        "scope": "openid email profile groups",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })  # fmt: skip
    cookie = json.dumps({"state": state, "verifier": verifier, "at": int(time.time())})
    return f"{meta['authorization_endpoint']}?{query}", cookie


def finish(
    conn: sqlite3.Connection, settings: Settings, code: str, state: str, cookie: str | None, redirect_uri: str,
    transport: Any = None,
) -> dict[str, Any]:  # fmt: skip
    """Exchange the code; return who signed in: {email, name, role}."""
    found = config(conn, settings)
    if found is None:
        raise ProblemError(404, "not-set-up", "Studio sign-in isn't set up", None)
    try:
        saved = json.loads(cookie or "")
    except ValueError:
        saved = {}
    if (
        not saved
        or not secrets.compare_digest(str(saved.get("state", "")), state)
        or time.time() - int(saved.get("at", 0)) > STATE_LIFETIME
    ):
        raise ProblemError(400, "bad-state", "That sign-in took too long or came from elsewhere", "Please try again.")
    meta = discover(found["issuer"], transport)
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": found["client_id"],
        "code_verifier": saved["verifier"],
    }
    if found.get("client_secret"):
        form["client_secret"] = found["client_secret"]
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            token = client.post(meta["token_endpoint"], data=form)
            if token.status_code != 200:
                raise ProblemError(401, "studio-refused", "Studio sign-in didn't accept that", None)
            access = token.json().get("access_token")
            info = client.get(meta["userinfo_endpoint"], headers={"Authorization": f"Bearer {access}"})
    except httpx.HTTPError as error:
        raise ProblemError(502, "studio-unreachable", "Studio sign-in couldn't be reached", str(error)) from None
    if info.status_code != 200:
        raise ProblemError(401, "studio-refused", "Studio sign-in didn't say who you are", None)
    claims = info.json()
    email = str(claims.get("email") or "").strip().lower()
    if not email or claims.get("email_verified") is False:
        raise ProblemError(403, "no-email", "Your Studio account needs a verified email address", None)
    groups = claims.get("groups") or []
    if isinstance(groups, str):
        groups = [groups]
    role = None
    if found.get("owner_group", DEFAULT_OWNER_GROUP) in groups:
        role = "owner"
    elif found.get("user_group", DEFAULT_USER_GROUP) in groups:
        role = "user"
    if role is None:
        raise ProblemError(
            403, "no-access", "You haven't been given BookingStudio", "Ask whoever manages your Studio apps."
        )
    name = str(claims.get("name") or claims.get("preferred_username") or email.split("@")[0])
    return {"email": email, "name": name, "role": role}
