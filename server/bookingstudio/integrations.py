"""
BookingStudio ·
server/bookingstudio/integrations.py

Webhooks and Studio Apps integrations.

Webhooks: when a booking changes, each matching webhook is sent a JSON message, signed with
its secret (`X-BookingStudio-Signature: sha256=<HMAC of the body>`), so the receiver can check
it came from here. Use them to connect anything: LedgerStudio, FormStudio, a CRM, Zapier.

MailStudio: when a customer ticks "Send me the newsletter", they're added to a MailStudio list
through MailStudio's API, with the booking recorded as how consent was given.

Everything goes through the outbox, so a server that's down is tried again later.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

import httpx

from . import outbox, secretbox, store
from .db import now
from .errors import ProblemError

EVENTS = ("created", "requested", "approved", "declined", "rescheduled", "cancelled", "no_show")
TIMEOUT = 10.0


def booking_body(conn: sqlite3.Connection, booking_id: str) -> dict[str, Any] | None:
    """What a webhook is told about a booking."""
    row = conn.execute(
        "SELECT b.*, u.name AS user_name, u.email AS user_email, c.name AS customer_name, c.email AS customer_email,"
        " c.phone AS customer_phone, t.slug AS type_slug FROM bookings b JOIN users u ON u.id = b.user_id"
        " JOIN customers c ON c.id = b.customer_id LEFT JOIN booking_types t ON t.id = b.type_id WHERE b.id = ?",
        (booking_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "status": row["status"],
        "title": row["title"],
        "type_id": row["type_id"],
        "type_slug": row["type_slug"],
        "start": row["start_utc"],
        "end": row["end_utc"],
        "location_kind": row["location_kind"],
        "location": row["location_value"],
        "with": {"id": row["user_id"], "name": row["user_name"], "email": row["user_email"]},
        "customer": {
            "id": row["customer_id"],
            "name": row["customer_name"],
            "email": row["customer_email"],
            "phone": row["customer_phone"],
            "time_zone": row["customer_tz"],
        },
        "answers": json.loads(row["answers"]),
        "newsletter": bool(row["newsletter"]),
        "cancel_reason": row["cancel_reason"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def queue_for_booking(conn: sqlite3.Connection, booking: sqlite3.Row, event: str) -> None:
    """Queue webhook deliveries and integration calls for a booking change."""
    for hook in conn.execute("SELECT id, events FROM webhooks WHERE active = 1"):
        wanted = json.loads(hook["events"])
        if not wanted or event in wanted:
            outbox.add(conn, "webhook", {"webhook_id": hook["id"], "event": event}, booking_id=booking["id"])
    if booking["newsletter"] and event in ("created", "approved") and mailstudio_config(conn):
        outbox.add(conn, "mailstudio", {}, booking_id=booking["id"])


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def send_webhook(
    conn: sqlite3.Connection, hook: sqlite3.Row, event: str, booking: dict[str, Any] | None, account: str,
    transport: Any,
) -> None:  # fmt: skip
    message = {
        "event": f"booking.{event}",
        "account": account,
        "sent_at": datetime.now(UTC).isoformat(),
        "booking": booking,
    }
    body = json.dumps(message).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "BookingStudio",
        "X-BookingStudio-Event": f"booking.{event}",
        "X-BookingStudio-Signature": sign(hook["secret"], body),
    }
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            response = client.post(hook["url"], content=body, headers=headers)
    except httpx.HTTPError as error:
        _status(conn, hook["id"], f"couldn't connect ({type(error).__name__})")
        raise ProblemError(502, "webhook-failed", f"Webhook {hook['name']} couldn't be reached", str(error)) from None
    _status(conn, hook["id"], str(response.status_code))
    if response.status_code >= 300:
        raise ProblemError(502, "webhook-failed", f"Webhook {hook['name']} answered {response.status_code}", None)


def _status(conn: sqlite3.Connection, hook_id: str, status: str) -> None:
    conn.execute("UPDATE webhooks SET last_status = ? WHERE id = ?", (f"{status} at {now()}", hook_id))


# ---------------------------------------------------------------------------
# MailStudio


def mailstudio_config(conn: sqlite3.Connection) -> dict[str, Any] | None:
    found = store.get(conn, "mailstudio")
    return found if found and found.get("url") and found.get("key") else None


def mailstudio_request(
    conn: sqlite3.Connection, settings: Any, method: str, path: str, body: Any = None, transport: Any = None
) -> httpx.Response:
    config = mailstudio_config(conn)
    if config is None:
        raise ProblemError(409, "not-connected", "MailStudio isn't connected", None)
    key = secretbox.decrypt(settings, config["key"])
    if not key:
        raise ProblemError(409, "key-unreadable", "Enter the MailStudio API key again", None)
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            return client.request(
                method, config["url"].rstrip("/") + "/api/v1" + path, json=body,
                headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            )  # fmt: skip
    except httpx.HTTPError as error:
        raise ProblemError(502, "mailstudio-unreachable", "MailStudio couldn't be reached", str(error)) from None


def add_subscriber(conn: sqlite3.Connection, settings: Any, booking_id: str, transport: Any) -> bool:
    """Subscribe the booking's customer to the chosen MailStudio list (they asked to)."""
    config = mailstudio_config(conn)
    booking = booking_body(conn, booking_id)
    if config is None or booking is None or not booking["newsletter"]:
        return False
    customer = booking["customer"]
    first, _, last = customer["name"].partition(" ")
    org = store.organisation(conn)["name"]
    consent = {"source": f"Ticked 'Send me the newsletter' when booking with {org} (BookingStudio)"}
    made = mailstudio_request(
        conn, settings, "POST", "/contacts",
        {"email": customer["email"], "first_name": first, "last_name": last, "lists": [config["list_id"]],
         "consent": consent},
        transport,
    )  # fmt: skip
    if made.status_code in (200, 201):
        return True
    if made.status_code == 409:  # already a contact: subscribe them to the list
        found = mailstudio_request(conn, settings, "GET", f"/contacts?email={customer['email']}", None, transport)
        contacts = found.json().get("data", []) if found.status_code == 200 else []
        if contacts:
            added = mailstudio_request(
                conn, settings, "POST", f"/lists/{config['list_id']}/members",
                {"contact_ids": [contacts[0]["id"]], "consent": consent}, transport,
            )  # fmt: skip
            if added.status_code < 300:
                return True
    raise ProblemError(502, "mailstudio-failed", f"MailStudio answered {made.status_code}", made.text[:300])


def deliver(conn: sqlite3.Connection, ctx: Any, item: sqlite3.Row, payload: dict[str, Any], transport: Any) -> bool:
    """Send one queued webhook or integration call."""
    if item["kind"] == "webhook":
        hook = conn.execute("SELECT * FROM webhooks WHERE id = ? AND active = 1", (payload["webhook_id"],)).fetchone()
        if hook is None:
            return False
        send_webhook(conn, hook, payload["event"], booking_body(conn, item["booking_id"]), ctx.account, transport)
        return True
    if item["kind"] == "mailstudio":
        return add_subscriber(conn, ctx.settings, item["booking_id"], transport)
    return False
