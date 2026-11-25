# The BookingStudio API

Everything the web app does goes through the REST API at `/api/v1`. Interactive documentation is
at `/api/docs` on your install, and the OpenAPI description at `/api/v1/openapi.json`.

## API keys

Make a key in **Settings → Integrations → API keys** (shown once), and send it as

```
Authorization: Bearer bsk_…
```

A key acts with the owner's rights, except for things only a person does (their password, making
more keys). Revoke it to stop it at once.

Errors follow RFC 9457 (`application/problem+json`): `type` ends with a short name such as
`slot-taken`, with `title` and `detail` in plain words.

### Common calls

| | |
|---|---|
| `GET /bookings?start=…&end=…` | Bookings in a period (UTC ISO times) |
| `GET /bookings/{id}` | One booking, with its history |
| `POST /bookings` | Book for a customer: `type_id`, `start`, `customer {name, email}`, `answers`, `force`, `notify` |
| `POST /bookings/{id}/reschedule` | `start`, optionally `user_id` |
| `POST /bookings/{id}/cancel` | `reason`, `notify` |
| `GET /types?everyone=true` | Booking types |
| `GET /public/users/{person}/types/{type}/slots?start=&end=&tz=` | Free times (no key needed) |
| `GET /customers?q=` | Customers |
| `GET /export/bookings.csv` | Everything, as CSV |

## Webhooks

Add a webhook in **Settings → Integrations**. Each booking change sends a POST with JSON:

```json
{
  "event": "booking.created",
  "account": "main",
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

Check each message came from your install: `X-BookingStudio-Signature` is `sha256=` followed by
the HMAC-SHA256 of the raw body, keyed with the webhook's secret.

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
assert hmac.compare_digest(expected, request.headers["X-BookingStudio-Signature"])
```

Answer with any 2xx status. Anything else (or no answer in 10 seconds) is tried again after 1, 5
and 15 minutes, then 1, 3, 6 and 12 hours.

### LedgerStudio and FormStudio

Until LedgerStudio has its create-task endpoint, connect it (or anything else) with a webhook.
FormStudio forms link to booking pages directly, and a booking type can send customers a form to
fill in beforehand.
