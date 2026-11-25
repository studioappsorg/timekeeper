"""
BookingStudio ·
server/bookingstudio/api/integrations.py

/api/v1/integrations, /api/v1/api-keys and /api/v1/webhooks (owner only): connecting other
things to BookingStudio.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from typing import Annotated, Any

from fastapi import APIRouter, Request, Response
from pydantic import Field, field_validator

from .. import apikeys, audit, integrations, netguard, secretbox, store, studio
from ..db import now, transaction
from ..deps import Account, Db, OwnerPrincipal
from ..errors import ProblemError, not_found
from ..ids import new_id
from ..schemas import Strict

router = APIRouter(tags=["Integrations"])


def _https(value: str) -> str:
    value = value.strip().rstrip("/")
    if not value.startswith(("https://", "http://")):
        raise ValueError("Start the address with https://")
    return value


@router.get("/integrations", summary="What's connected")
def get_integrations(conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    mail = store.get(conn, "mailstudio") or {}
    sign_in = studio.config(conn)
    return {
        "jitsi": {"base_url": (store.get(conn, "jitsi") or {}).get("base_url", "")},
        "mailstudio": {
            "connected": bool(mail.get("url")),
            "url": mail.get("url", ""),
            "list_id": mail.get("list_id", ""),
            "list_name": mail.get("list_name", ""),
        },
        "studio": {
            "connected": sign_in is not None,
            "from_environment": bool(sign_in and sign_in.get("from_environment")),
            **{k: (sign_in or {}).get(k, "") for k in ("issuer", "client_id", "hub_url")},
            "owner_group": (sign_in or {}).get("owner_group", studio.DEFAULT_OWNER_GROUP),
            "user_group": (sign_in or {}).get("user_group", studio.DEFAULT_USER_GROUP),
        },
    }


class JitsiIn(Strict):
    base_url: Annotated[str, Field(max_length=300)] = ""

    @field_validator("base_url")
    @classmethod
    def _url(cls, value: str) -> str:
        return _https(value) if value.strip() else ""


@router.put("/integrations/jitsi", summary="Use your own Jitsi server")
def put_jitsi(body: JitsiIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    """Blank: meet.jit.si."""
    with transaction(conn):
        store.put(conn, "jitsi", {"base_url": body.base_url})
        audit.record(conn, person.actor, "integration.jitsi", None, base_url=body.base_url)
    return get_integrations(conn, person)


class MailStudioIn(Strict):
    url: Annotated[str, Field(max_length=300)]
    api_key: Annotated[str, Field(max_length=300)] = ""
    """Leave out to keep the saved key."""
    list_id: Annotated[str, Field(min_length=1, max_length=100)]

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        return _https(value)


@router.put("/integrations/mailstudio", summary="Connect MailStudio (newsletter sign-ups)")
def put_mailstudio(body: MailStudioIn, request: Request, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    """Checked straight away: the key must work and the list must exist."""
    settings = request.app.state.settings
    netguard.check(settings, body.url)
    old = store.get(conn, "mailstudio") or {}
    key = secretbox.encrypt(settings, body.api_key) if body.api_key else old.get("key", "")
    if not key:
        raise ProblemError(422, "key-needed", "Enter a MailStudio API key", "Make one in MailStudio under Settings.")
    with transaction(conn):
        store.put(conn, "mailstudio", {"url": body.url, "key": key, "list_id": body.list_id})
    found = integrations.mailstudio_request(
        conn, settings, "GET", f"/lists/{body.list_id}", None, request.app.state.http_transport
    )
    if found.status_code != 200:
        with transaction(conn):
            store.put(conn, "mailstudio", old) if old else store.forget(conn, "mailstudio")
        reason = {401: "MailStudio didn't accept the API key", 404: "There's no list with that id"}.get(
            found.status_code, f"MailStudio answered {found.status_code}"
        )
        raise ProblemError(422, "mailstudio-check", reason, None)
    with transaction(conn):
        store.put(conn, "mailstudio", {**store.get(conn, "mailstudio"), "list_name": found.json().get("name", "")})
        audit.record(conn, person.actor, "integration.mailstudio", None, url=body.url)
    return get_integrations(conn, person)


@router.delete("/integrations/mailstudio", summary="Disconnect MailStudio")
def delete_mailstudio(conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    with transaction(conn):
        store.forget(conn, "mailstudio")
        audit.record(conn, person.actor, "integration.mailstudio_removed")
    return get_integrations(conn, person)


class StudioIn(Strict):
    issuer: Annotated[str, Field(max_length=300)]
    client_id: Annotated[str, Field(min_length=1, max_length=200)]
    client_secret: Annotated[str, Field(max_length=300)] = ""
    hub_url: Annotated[str, Field(max_length=300)] = ""
    owner_group: Annotated[str, Field(min_length=1, max_length=100)] = studio.DEFAULT_OWNER_GROUP
    user_group: Annotated[str, Field(min_length=1, max_length=100)] = studio.DEFAULT_USER_GROUP

    @field_validator("issuer")
    @classmethod
    def _issuer(cls, value: str) -> str:
        return _https(value)

    @field_validator("hub_url")
    @classmethod
    def _hub(cls, value: str) -> str:
        return _https(value) if value.strip() else ""


@router.put("/integrations/studio", summary="Connect Sign in with Studio (StudioHub)")
def put_studio(body: StudioIn, request: Request, conn: Db, account: Account, person: OwnerPrincipal) -> dict[str, Any]:
    settings = request.app.state.settings
    studio.discover(body.issuer, request.app.state.http_transport)  # checks the address now
    old = store.get(conn, studio.SETTING) or {}
    secret = secretbox.encrypt(settings, body.client_secret) if body.client_secret else old.get("client_secret", "")
    with transaction(conn):
        store.put(conn, studio.SETTING, {**body.model_dump(), "client_secret": secret})
        audit.record(conn, person.actor, "integration.studio", None, issuer=body.issuer)
    result = get_integrations(conn, person)
    result["studio"]["callback_url"] = f"{settings.public_url(account)}/api/v1/auth/studio/callback"
    return result


@router.delete("/integrations/studio", summary="Disconnect Sign in with Studio")
def delete_studio(conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    """People who only sign in with Studio can't log in until it's connected again (or they're
    given a password with `bookingstudio reset-password`)."""
    with transaction(conn):
        store.forget(conn, studio.SETTING)
        audit.record(conn, person.actor, "integration.studio_removed")
    return get_integrations(conn, person)


# ---------------------------------------------------------------------------
# API keys


class KeyIn(Strict):
    name: Annotated[str, Field(min_length=1, max_length=100)]


@router.get("/api-keys", summary="API keys")
def list_keys(conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    return {"data": apikeys.listing(conn)}


@router.post("/api-keys", status_code=201, summary="Make an API key (shown once)")
def add_key(body: KeyIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    if person.api_key:
        raise ProblemError(403, "people-only", "API keys can't make API keys", None)
    with transaction(conn):
        key_id, key = apikeys.create(conn, body.name, person.id)
        audit.record(conn, person.actor, "api_key.made", key_id, name=body.name)
    return {"id": key_id, "name": body.name, "key": key}


@router.delete("/api-keys/{key_id}", status_code=204, summary="Revoke an API key")
def revoke_key(key_id: str, conn: Db, person: OwnerPrincipal) -> Response:
    with transaction(conn):
        if not apikeys.revoke(conn, key_id):
            raise not_found("API key", key_id)
        audit.record(conn, person.actor, "api_key.revoked", key_id)
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Webhooks


class WebhookIn(Strict):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    url: Annotated[str, Field(max_length=1000)]
    events: list[str] = []
    active: bool = True

    @field_validator("url")
    @classmethod
    def _url(cls, value: str) -> str:
        return _https(value)

    @field_validator("events")
    @classmethod
    def _events(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - set(integrations.EVENTS))
        if unknown:
            raise ValueError(f"Unknown events: {', '.join(unknown)}")
        return value


def _hook(row: sqlite3.Row, *, with_secret: bool = False) -> dict[str, Any]:
    out = {k: row[k] for k in ("id", "name", "url", "last_status", "created_at")}
    out["events"] = json.loads(row["events"])
    out["active"] = bool(row["active"])
    if with_secret:
        out["secret"] = row["secret"]
    return out


@router.get("/webhooks", summary="Webhooks")
def list_hooks(conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    rows = conn.execute("SELECT * FROM webhooks ORDER BY created_at").fetchall()
    return {"data": [_hook(r, with_secret=True) for r in rows], "events": list(integrations.EVENTS)}


@router.post("/webhooks", status_code=201, summary="Add a webhook")
def add_hook(body: WebhookIn, request: Request, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    netguard.check(request.app.state.settings, body.url)
    hook_id = new_id("webhook")
    with transaction(conn):
        conn.execute(
            "INSERT INTO webhooks (id, name, url, secret, events, active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (hook_id, body.name, body.url, "whsec_" + secrets.token_urlsafe(24), json.dumps(body.events),
             int(body.active), now()),
        )  # fmt: skip
        audit.record(conn, person.actor, "webhook.added", hook_id, url=body.url)
    return _hook(conn.execute("SELECT * FROM webhooks WHERE id = ?", (hook_id,)).fetchone(), with_secret=True)


@router.put("/webhooks/{hook_id}", summary="Change a webhook")
def put_hook(hook_id: str, body: WebhookIn, request: Request, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    netguard.check(request.app.state.settings, body.url)
    with transaction(conn):
        changed = conn.execute(
            "UPDATE webhooks SET name = ?, url = ?, events = ?, active = ? WHERE id = ?",
            (body.name, body.url, json.dumps(body.events), int(body.active), hook_id),
        ).rowcount
        if not changed:
            raise not_found("Webhook", hook_id)
        audit.record(conn, person.actor, "webhook.changed", hook_id)
    return _hook(conn.execute("SELECT * FROM webhooks WHERE id = ?", (hook_id,)).fetchone(), with_secret=True)


@router.delete("/webhooks/{hook_id}", status_code=204, summary="Remove a webhook")
def delete_hook(hook_id: str, conn: Db, person: OwnerPrincipal) -> Response:
    with transaction(conn):
        if not conn.execute("DELETE FROM webhooks WHERE id = ?", (hook_id,)).rowcount:
            raise not_found("Webhook", hook_id)
        audit.record(conn, person.actor, "webhook.removed", hook_id)
    return Response(status_code=204)


@router.post("/webhooks/{hook_id}/test", summary="Send a test message now")
def test_hook(hook_id: str, request: Request, conn: Db, account: Account, _: OwnerPrincipal) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM webhooks WHERE id = ?", (hook_id,)).fetchone()
    if row is None:
        raise not_found("Webhook", hook_id)
    integrations.send_webhook(conn, row, "test", None, account, request.app.state.http_transport)
    return {"sent": True}
