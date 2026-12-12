# The Bookings API

Everything the web app does goes through the REST API at `/api/v1`. Interactive documentation is
at `/api/docs` on your install, and the OpenAPI description at `/api/v1/openapi.json`.

## API keys

Make a key in **Settings → Integrations → API keys** (shown once), and send it as

```
Authorization: Bearer tkk_…
```

A key acts with the owner's rights, except for things only a person does (their password, making
more keys). Revoke it to stop it at once.

Errors follow RFC 9457 (`application/problem+json`): `type` ends with a short name such as
`slot-taken`, with `title` and `detail` in plain words.

### Common calls

| | |
|---|---|
| `GET /bookings?start=…&end=…` | Bookings in a period (UTC ISO times); places in group sessions too with `places=true` |
| `GET /bookings/{id}` | One booking, with its history |
| `POST /bookings` | Book for a customer: `type_id`, `start`, `customer {name, email}`, `answers`, `force`, `notify` |
| `POST /bookings/{id}/reschedule` | `start`, optionally `user_id` |
| `POST /bookings/{id}/cancel` | `reason`, `notify` |
| `GET /types?everyone=true` | Booking types (`kind` is `appointment` or `group`) |
| `GET /sessions?start=…&end=…` | Group sessions in a period, with `booked` and `places_left` |
| `POST /sessions` | Add a session: `type_id`, `start`, optionally `user_id`, `room_id`, `capacity` |
| `GET /sessions/{id}` | One session, with its `places` and history |
| `PATCH /sessions/{id}` | Change this session only: `start`, `user_id`, `room_id` (`""` for none), `capacity`, `note`, `notify` |
| `POST /sessions/{id}/cancel` | Cancel it and every place in it: `reason`, `notify` |
| `POST /sessions/{id}/places` | Give someone a place: `customer {name, email}`, `over`, `notify`; `409 session-full` when full |
| `GET /timetable` | The weekly timetable (business time zone), and dates it couldn't make |
| `POST /timetable` | Owners: `type_id`, `user_id`, `weekdays [1–7]`, `start_min`, `starts_on`, optionally `room_id`, `capacity`, `ends_on` |
| `PUT /timetable/{id}` | Change one, with `apply`: `future` (booked sessions listed in `to_check`) or `new` |
| `POST /timetable/{id}/end` | `last_day`, or none to remove it |
| `GET /rooms` | Rooms (`POST`, `PUT /rooms/{id}` and `DELETE` for owners) |
| `GET /public/users/{person}/types/{type}/slots?start=&end=&tz=` | Free times (no key needed) |
| `GET /public/classes?start=&days=&tz=&group=` | Group sessions customers can book, by date, with `places_left`, `full` and `open` (no key needed) |
| `POST /public/sessions/{id}/book` | Book a place: `name`, `email`, `answers`; `409 session-full`, `too-late`, `too-early` |
| `GET /customers?q=` | Customers |
| `GET /export/bookings.csv` | Everything, as CSV |

## Webhooks

Add a webhook in **Settings → Integrations**. Each booking change sends a POST with JSON. From
0.14 it's the Studio Apps event (contract 2), the same one StudioHub receives, with the booking
in `data`; `event`, `sent_at` and `booking` are the body before 0.14, kept until 0.16:

```json
{
  "id": "booking-42",
  "type": "booking.created",
  "account": "main",
  "occurred_at": "2026-11-25T11:02:00Z",
  "actor": {"type": "customer", "email": "cara@example.com", "name": "Cara"},
  "data": { …the booking, as `booking` below… },
  "link": "/bookings/bkg_…",
  "caused_by": "run_…",
  "event": "booking.created",
  "sent_at": "2026-11-25T11:02:00+00:00",
  "booking": {
    "id": "bkg_…", "status": "confirmed", "title": "Consultation", "type_slug": "consultation",
    "start": "2026-11-26T02:00:00Z", "end": "2026-11-26T03:00:00Z",
    "location_kind": "jitsi", "location": "https://meet.jit.si/…",
    "with": {"id": "usr_…", "name": "Olive Owner", "email": "olive@example.com"},
    "customer": {"id": "cus_…", "name": "Cara", "email": "cara@example.com", "phone": "", "time_zone": "Europe/London"},
    "answers": [{"id": "topic", "label": "What would you like to talk about?", "answer": "…"}],
    "newsletter": false, "cancel_reason": "", "created_at": "…", "updated_at": "…"
  }
}
```

Events: `booking.created`, `booking.requested`, `booking.approved`, `booking.declined`,
`booking.rescheduled`, `booking.cancelled`, `booking.no_show` (and `booking.test` from *Test*).

Check each message came from your install: `X-Bookings-Signature` is `sha256=` followed by
the HMAC-SHA256 of the raw body, keyed with the webhook's secret.

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
assert hmac.compare_digest(expected, request.headers["X-Bookings-Signature"])
```

Answer with any 2xx status. Anything else (or no answer in 10 seconds) is tried again after 1, 5
and 15 minutes, then 1, 3, 6 and 12 hours.

`id` is the same on every retry of one delivery. `caused_by` is there only when a StudioHub
automation made the change.

## StudioHub automations

Behind StudioHub the same events go to the hub, and its automations can call two actions:

| Action | Input | Gives back |
| --- | --- | --- |
| `booking.create` | `type_id`, `start` (with its zone), `customer {name, email, phone, time_zone}`, `answers`, `duration`, `location`, `notes`, `force`, `notify` | `booking_id`, `status`, `title`, `start`, `end`, `customer_id`, `with` |
| `booking.cancel` | `booking_id`, `reason`, `notify` | `booking_id`, `status` |

They follow the team's own rules (a time is never booked twice) and are for automations made by
someone who's an owner in Bookings. Each is done once per `Idempotency-Key`, kept with the
booking for 7 days. A time that's taken, or a booking already cancelled, is `422`.

### Ledger and FormStudio

Until Ledger has its create-task endpoint, connect it (or anything else) with a webhook.
FormStudio forms link to booking pages directly, and a booking type can send customers a form to
fill in beforehand.
