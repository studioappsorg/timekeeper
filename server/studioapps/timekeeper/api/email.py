"""
Timekeeper ·
server/studioapps/timekeeper/api/email.py

/api/v1/email:

the install's SMTP settings (owner only), and a test message. Everything that sends email
sends it through these settings (see mail.py).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, Request, Response
from pydantic import Field, field_validator

from .. import audit, mail
from ..db import transaction
from ..deps import Db, OwnerPrincipal
from ..errors import ProblemError
from ..schemas import Strict

router = APIRouter(prefix="/email", tags=["Email"])

ADDRESS = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")


def _address(value: str, *, blank: bool = False) -> str:
    value = value.strip()
    if blank and not value:
        return ""
    if not ADDRESS.match(value):
        raise ValueError("Enter an email address, like name@example.com")
    return value


class EmailSettings(Strict):
    host: Annotated[str, Field(min_length=1, max_length=253)]
    port: Annotated[int, Field(ge=1, le=65535)] = 587
    security: mail.Security = "starttls"
    """starttls (usually port 587), ssl (SSL/TLS from the start, usually 465), or none."""
    username: Annotated[str, Field(max_length=320)] = ""
    password: Annotated[str, Field(max_length=500)] | None = None
    """Leave out to keep the saved password; "" removes it."""
    from_address: Annotated[str, Field(max_length=320)]
    from_name: Annotated[str, Field(max_length=100)] = ""
    reply_to: Annotated[str, Field(max_length=320)] = ""

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        value = value.strip()
        if not re.match(r"^[A-Za-z0-9.-]+$", value):
            raise ValueError("Enter the server's name, like smtp.example.com (no https:// or port)")
        return value

    @field_validator("from_address")
    @classmethod
    def _from(cls, value: str) -> str:
        return _address(value)

    @field_validator("reply_to")
    @classmethod
    def _reply(cls, value: str) -> str:
        return _address(value, blank=True)


class TestMessage(Strict):
    to: Annotated[str, Field(max_length=320)] = ""
    """Where to send it; your own address if left out."""


@router.get("", summary="The SMTP settings (never the password)")
def get_email(request: Request, conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    """Behind StudioHub, `through_hub` is true: the hub sends every email and these aren't used."""
    return mail.public(conn, request.app.state.settings)


@router.put("", summary="Save the SMTP settings")
def put_email(body: EmailSettings, request: Request, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    values = body.model_dump(exclude={"password"})
    with transaction(conn):
        mail.save(conn, request.app.state.settings, values, body.password)
        audit.record(conn, person.actor, "email.saved", None, host=values["host"])
    return mail.public(conn, request.app.state.settings)


@router.delete("", summary="Remove the SMTP settings", status_code=204)
def delete_email(conn: Db, person: OwnerPrincipal) -> Response:
    with transaction(conn):
        mail.forget(conn)
        audit.record(conn, person.actor, "email.removed")
    return Response(status_code=204)


@router.post("/test", summary="Send a test message")
def test_email(body: TestMessage, request: Request, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    to = body.to.strip()
    if to:
        try:
            to = _address(to)
        except ValueError as error:
            raise ProblemError(422, "bad-address", str(error), None) from None
    else:
        row = conn.execute("SELECT email FROM users WHERE id = ?", (person.id,)).fetchone()
        to = row["email"] if row else ""
    if not to:
        raise ProblemError(422, "bad-address", "Enter an address to send the test to", None)
    mail.send(
        conn,
        request.app.state.settings,
        to,
        "Timekeeper: test message",
        "This is a test message from Timekeeper.\n\n"
        "If you can read it, email is set up: booking confirmations, reminders and login codes will "
        "come from this server and address.\n",
    )
    return {"sent": True, "to": to}


# ---------------------------------------------------------------------------
# Messages: the wording of each email


class TemplateIn(Strict):
    subject: Annotated[str, Field(min_length=1, max_length=300)]
    body: Annotated[str, Field(min_length=1, max_length=10000)]
    enabled: bool = True


class PreviewIn(Strict):
    subject: Annotated[str, Field(max_length=300)]
    body: Annotated[str, Field(max_length=10000)]


def _known(audience: str, event: str) -> None:
    from .. import notify

    if event not in notify.DEFAULTS.get(audience, {}):
        raise ProblemError(404, "not-found", "No such message", None)


@router.get("/templates", summary="Every message's wording")
def get_templates(conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    from .. import notify

    return {"templates": notify.templates(conn), "placeholders": notify.PLACEHOLDERS}


@router.put("/templates/{audience}/{event}", summary="Change a message")
def put_template(audience: str, event: str, body: TemplateIn, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    from .. import store

    _known(audience, event)
    with transaction(conn):
        saved = store.get(conn, "templates", {}) or {}
        saved.setdefault(audience, {})[event] = body.model_dump()
        store.put(conn, "templates", saved)
        audit.record(conn, person.actor, "template.changed", None, audience=audience, event=event)
    return get_templates(conn, person)


@router.delete("/templates/{audience}/{event}", summary="Go back to the standard wording")
def reset_template(audience: str, event: str, conn: Db, person: OwnerPrincipal) -> dict[str, Any]:
    from .. import store

    _known(audience, event)
    with transaction(conn):
        saved = store.get(conn, "templates", {}) or {}
        saved.get(audience, {}).pop(event, None)
        store.put(conn, "templates", saved)
        audit.record(conn, person.actor, "template.reset", None, audience=audience, event=event)
    return get_templates(conn, person)


@router.post("/templates/{audience}/{event}/preview", summary="How a message reads, with sample details")
def preview_template(
    audience: str, event: str, body: PreviewIn, request: Request, conn: Db, _: OwnerPrincipal
) -> dict[str, str]:
    from .. import notify
    from ..deps import get_account

    _known(audience, event)
    ctx = notify.Context(request.app.state.settings, get_account(request))
    return notify.preview(conn, ctx, audience, event, body.subject, body.body)


@router.get("/problems", summary="Emails and calls that haven't gone through")
def problems(conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    from .. import outbox

    return {"data": outbox.problems(conn)}


@router.post("/problems/{item_id}/retry", summary="Try a failed one again now")
def retry(item_id: int, conn: Db, _: OwnerPrincipal) -> dict[str, Any]:
    from .. import outbox

    with transaction(conn):
        if not outbox.retry(conn, item_id):
            raise ProblemError(404, "not-found", "Nothing to retry", None)
    return {"retrying": True}
