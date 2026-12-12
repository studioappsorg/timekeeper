"""
Bookings ·
server/studioapps/bookings/integrations.py

Webhooks and Studio Apps integrations.

Webhooks: when a booking changes, each matching webhook is sent a JSON message, signed with
its secret (`X-Bookings-Signature: sha256=<HMAC of the body>`), so the receiver can check
it came from here. Use them to connect anything: Ledger, FormStudio, a CRM, Zapier.

Campaign: when a customer ticks "Send me the newsletter", they're added to a Campaign list
through Campaign's API, with the booking recorded as how consent was given.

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
from zoneinfo import ZoneInfo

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


HUB_EVENTS = False
"""Behind StudioHub: booking changes are told to the hub for its activity feed (set at start)."""
FEED_EVENTS = ("created", "requested", "approved", "rescheduled", "cancelled")


def queue_for_booking(conn: sqlite3.Connection, booking: sqlite3.Row, event: str) -> None:
    """Queue webhook deliveries and integration calls for a booking change. A change an
    automation made carries its run (`caused_by`), so StudioHub can stop loops."""
    from .hubactions import caused_by

    cause = {"caused_by": caused_by()} if caused_by() else {}
    if HUB_EVENTS and event in FEED_EVENTS:
        outbox.add(conn, "hub", {"event": event, **cause}, booking_id=booking["id"])
    for hook in conn.execute("SELECT id, events FROM webhooks WHERE active = 1"):
        wanted = json.loads(hook["events"])
        if not wanted or event in wanted:
            outbox.add(conn, "webhook", {"webhook_id": hook["id"], "event": event, **cause}, booking_id=booking["id"])
    if booking["newsletter"] and event in ("created", "approved") and campaign_config(conn):
        outbox.add(conn, "campaign", {}, booking_id=booking["id"])


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def event_body(
    event: str, booking: dict[str, Any] | None, account: str | None, *, event_id: str, base_path: str = "",
    caused_by: str | None = None,
) -> dict[str, Any]:  # fmt: skip
    """The contract 2 event (StudioHub design §4.3), the same for the hub and for webhooks."""
    body: dict[str, Any] = {
        "id": event_id,
        "type": f"booking.{event}",
        "account": account,
        "occurred_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "actor": (
            {"type": "customer", "email": booking["customer"]["email"], "name": booking["customer"]["name"]}
            if booking else None
        ),
        "data": booking,
        "link": f"{base_path}/bookings/{booking['id']}" if booking else None,
    }  # fmt: skip
    if caused_by:
        body["caused_by"] = caused_by
    return body


def send_webhook(
    conn: sqlite3.Connection, hook: sqlite3.Row, event: str, booking: dict[str, Any] | None, account: str,
    transport: Any, *, event_id: str = "", caused_by: str | None = None,
) -> None:  # fmt: skip
    """The contract 2 event, plus (until 0.16) the keys webhooks had before 0.14."""
    message = {
        **event_body(event, booking, account or None, event_id=event_id or f"test-{now()}", caused_by=caused_by),
        "event": f"booking.{event}",
        "sent_at": datetime.now(UTC).isoformat(),
        "booking": booking,
    }
    body = json.dumps(message).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Bookings",
        "X-Bookings-Event": f"booking.{event}",
        "X-Bookings-Signature": sign(hook["secret"], body),
        # The name before 0.17.0, sent too for one more release so receivers have time to change.
        "X-Timekeeper-Signature": sign(hook["secret"], body),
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
# Campaign


def campaign_config(conn: sqlite3.Connection) -> dict[str, Any] | None:
    found = store.get(conn, "campaign")
    return found if found and found.get("url") and found.get("key") else None


def campaign_request(
    conn: sqlite3.Connection, settings: Any, method: str, path: str, body: Any = None, transport: Any = None
) -> httpx.Response:
    config = campaign_config(conn)
    if config is None:
        raise ProblemError(409, "not-connected", "Campaign isn't connected", None)
    key = secretbox.decrypt(settings, config["key"])
    if not key:
        raise ProblemError(409, "key-unreadable", "Enter the Campaign API key again", None)
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            return client.request(
                method, config["url"].rstrip("/") + "/api/v1" + path, json=body,
                headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            )  # fmt: skip
    except httpx.HTTPError as error:
        raise ProblemError(502, "campaign-unreachable", "Campaign couldn't be reached", str(error)) from None


def add_subscriber(conn: sqlite3.Connection, settings: Any, booking_id: str, transport: Any) -> bool:
    """Subscribe the booking's customer to the chosen Campaign list (they asked to)."""
    config = campaign_config(conn)
    booking = booking_body(conn, booking_id)
    if config is None or booking is None or not booking["newsletter"]:
        return False
    customer = booking["customer"]
    first, _, last = customer["name"].partition(" ")
    org = store.organisation(conn)["name"]
    consent = {"source": f"Ticked 'Send me the newsletter' when booking with {org} (Bookings)"}
    made = campaign_request(
        conn, settings, "POST", "/contacts",
        {"email": customer["email"], "first_name": first, "last_name": last, "lists": [config["list_id"]],
         "consent": consent},
        transport,
    )  # fmt: skip
    if made.status_code in (200, 201):
        return True
    if made.status_code == 409:  # already a contact: subscribe them to the list
        found = campaign_request(conn, settings, "GET", f"/contacts?email={customer['email']}", None, transport)
        contacts = found.json().get("data", []) if found.status_code == 200 else []
        if contacts:
            added = campaign_request(
                conn, settings, "POST", f"/lists/{config['list_id']}/members",
                {"contact_ids": [contacts[0]["id"]], "consent": consent}, transport,
            )  # fmt: skip
            if added.status_code < 300:
                return True
    raise ProblemError(502, "campaign-failed", f"Campaign answered {made.status_code}", made.text[:300])


def deliver(conn: sqlite3.Connection, ctx: Any, item: sqlite3.Row, payload: dict[str, Any], transport: Any) -> bool:
    """Send one queued webhook or integration call."""
    if item["kind"] == "webhook":
        hook = conn.execute("SELECT * FROM webhooks WHERE id = ? AND active = 1", (payload["webhook_id"],)).fetchone()
        if hook is None:
            return False
        send_webhook(
            conn, hook, payload["event"], booking_body(conn, item["booking_id"]), ctx.account, transport,
            event_id=f"booking-{item['id']}", caused_by=payload.get("caused_by"),
        )  # fmt: skip
        return True
    if item["kind"] == "campaign":
        return add_subscriber(conn, ctx.settings, item["booking_id"], transport)
    if item["kind"] == "hub":
        return tell_hub(conn, ctx.settings, ctx.account, item, payload["event"], transport, payload.get("caused_by"))
    return False


def tell_hub(conn: sqlite3.Connection, settings: Any, account: str, item: sqlite3.Row, event: str,
             transport: Any, caused_by: str | None = None) -> bool:  # fmt: skip
    """A booking change for StudioHub's activity feed (contract 2 events): the same event as the
    webhooks send, `booking.<event>`. Each outbox item is one event, so its id is the event's:
    the hub keeps a repeat once."""
    from .hub import SLUG

    if not (settings.hub and settings.hub_url and settings.app_credential):
        return False
    booking = booking_body(conn, item["booking_id"])
    if booking is None:
        return False
    # In the team member's time zone, where their hours are; else the business's.
    mine = conn.execute("SELECT time_zone FROM users WHERE id = ?", (booking["with"]["id"],)).fetchone()
    zone = (mine["time_zone"] if mine else "") or store.organisation(conn)["time_zone"] or "UTC"
    try:
        when = datetime.fromisoformat(booking["start"].replace("Z", "+00:00")).astimezone(ZoneInfo(zone))
        booking["when"] = when.strftime("%a %-d %b, %-I:%M %p").replace(" 0", " ")
    except (ValueError, KeyError):
        booking["when"] = booking["start"]
    body = event_body(
        event, booking, account, event_id=f"booking-{item['id']}", base_path=settings.base_path,
        caused_by=caused_by,
    )  # fmt: skip
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            response = client.post(
                f"{settings.hub_url}/_hub/api/apps/{SLUG}/events", json=body,
                headers={"Authorization": f"Bearer {settings.app_credential}"},
            )  # fmt: skip
    except httpx.HTTPError as error:
        raise ProblemError(502, "hub-unreachable", "StudioHub couldn't be reached", str(error)) from None
    if response.status_code >= 300:
        raise ProblemError(502, "hub-refused", f"StudioHub answered {response.status_code}", response.text[:300])
    return True
