# BookingStudio

Appointment booking for small businesses and organisations, self-hosted. Part of
[Studio Apps](https://getstudioapps.com): everything you need, nothing you don't.

Publish your availability, share a link, and customers book a time without needing an account.
They get a confirmation with a calendar file and reminders, and can move or cancel within your rules.
Your team sees everything on a week calendar.

- **Availability:** weekly hours with breaks, several schedules, dates with different hours, leave, holidays and blocked time.
- **Booking types:** length (or a choice of lengths), in person, phone, Jitsi video or your own meeting link, notice, booking window, buffers, daily limits, your own questions, approval first if you like.
- **No double bookings:** every booking is checked again the moment it's made, inside a database lock, with a trigger as a safety net. Tested with twenty customers choosing the same time at once.
- **Time zones done properly:** your hours stay put when clocks change; customers see times in their own zone.
- **Calendars:** connect Google, Outlook, iCloud, Fastmail or Nextcloud (iCal address or CalDAV) so busy times are blocked; subscribe to your bookings from any calendar app.
- **Email** through your own SMTP service: confirmations, reminders, changes and team alerts, all rewordable.
- **Team:** owners and team members, two-factor login by emailed code, and Sign in with Studio (StudioHub).
- **Connections:** REST API with keys, signed webhooks, MailStudio newsletter sign-ups, an embed script for your website.
- **Your data:** one SQLite file per account; download it, or bookings and customers as CSV, any time.

## Install

On a fresh Ubuntu or Debian server, with a domain name pointing at it:

```sh
curl -fsSL https://booking.getstudioapps.com | sudo bash
```

The installer sets up Docker, BookingStudio and Caddy (which handles HTTPS), a `bookingstudio`
command for updates and backups, and a daily backup. Open your address: the first person to
sign up becomes the owner. See [install/README.md](install/README.md).

## Develop

Open the folder in VS Code and press **F5** (Run and Debug → BookingStudio). The first run makes
the Python environment and installs the web app's packages; then the server starts on port 8120,
rebuilds the web app as you save, and opens your browser. See [VS Code Setup.md](VS%20Code%20Setup.md).

| | |
|---|---|
| `server/` | Python 3.12, FastAPI, SQLite (no ORM), numbered SQL migrations. API docs at `/api/docs`. |
| `web/` | Preact and TypeScript, built with esbuild. |
| `install/` | The one-line installer (Docker, Caddy, backups). |
| `docs/` | The user guide, API and webhooks, hosting, and the design document. |

Checks, as on GitHub: `cd server && ruff check . && mypy bookingstudio && pytest -q`, and
`cd web && npm run typecheck && npm test && npm run build`. Browser tests: `pytest -m e2e`.

## Licence

MIT. BookingStudio's scheduling engine is ported from [Cal.diy](https://github.com/calcom/cal.diy)
(MIT); see [NOTICE.md](NOTICE.md).
