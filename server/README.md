# Timekeeper server

The API (FastAPI), the background worker and the command line, in `timekeeper/`:

| | |
|---|---|
| `engine.py` | The scheduling engine (pure functions; ported from Cal.diy) |
| `availability.py` | Loads hours, exceptions and busy times for the engine |
| `bookings.py` | Booking, moving and cancelling, atomically |
| `events.py`, `outbox.py`, `worker.py` | What happens after a change, queued and sent in the background |
| `notify.py`, `ics.py`, `mail.py` | Emails and calendar files |
| `calendars.py` | Reading connected calendars (iCal, CalDAV) |
| `integrations.py` | Webhooks, Campaign |
| `hub.py` | Behind StudioHub: the gateway's headers, the hub's `/_studio/` calls |
| `tenancy.py`, `db.py`, `migrations/` | Accounts, SQLite and schema migrations |
| `api/` | The REST endpoints |

```sh
pip install -e ".[dev]"
timekeeper serve --port 8120
pytest -q
```
