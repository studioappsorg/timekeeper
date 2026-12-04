# Timekeeper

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
- **Team:** owners and team members, two-factor login by emailed code, or sign-in by StudioHub.
- **Connections:** REST API with keys, signed webhooks, Campaign newsletter sign-ups, an embed script for your website.
- **Your data:** one SQLite file per account; download it, or bookings and customers as CSV, any time.

## Install

On a fresh Ubuntu or Debian server, with a domain name pointing at it:

```sh
curl -fsSL https://getstudioapps.com/timekeeper | sudo bash
```

The installer sets up Docker and the server's shared Caddy (which handles HTTPS for every Studio
app on the server), runs Timekeeper behind it, and adds a `timekeeper` command for updates and
backups, and a daily backup. Open your address: the first person to sign up becomes the owner.
See [install/README.md](install/README.md). To run it with the other Studio apps behind one
sign-in, install [StudioHub](https://getstudioapps.com/hub) and add Timekeeper there.

## Behind StudioHub

Timekeeper can also run as one of the Studio Apps behind [StudioHub](https://getstudioapps.com/hub),
which installs it from Account > Apps. StudioHub then signs people in, and its roles (Owner and
Team member) are Timekeeper's. Set `STUDIO_HUB=on` and Timekeeper:

- serves everything under `STUDIO_BASE_PATH` (`/timekeeper`), with StudioHub's bar on the team's
  pages (not on customers');
- takes the account and person from the gateway's `X-Studio-*` headers, and believes them only
  from `STUDIO_GATEWAY_IPS`. Its own login, two-factor login, passwords and adding or removing
  people are off; people and roles are managed in StudioHub, and each person still sets their own
  booking address and time zone;
- keeps each account's bookings in StudioHub's account folder,
  `TIMEKEEPER_DATA_DIR/<account>/timekeeper/timekeeper.db`, and its secret key in
  `TIMEKEEPER_DATA_DIR/_apps/timekeeper/`;
- lets customers' pages through with nobody signed in: booking pages (`/book/…`), the private
  links to move or cancel (`/manage/…`), `embed.js`, and calendar feeds. Its manifest lists them
  as `public_paths`, so the hub's gateway skips sign-in for them;
- answers StudioHub at `/_studio/…` (manifest, health, provisioning, people, sync, stats, and
  moving Timekeeper logins over), checking the hub's signed token against `STUDIO_HUB_URL`'s keys;
- never calls the Studio apps' own network (`172.31.250.0/24`) for webhooks, calendars or
  Campaign; on a hosted hub, no private address at all.

| Variable | Meaning |
| --- | --- |
| `STUDIO_HUB` | `on` behind StudioHub; otherwise Timekeeper runs on its own, exactly as before |
| `STUDIO_BASE_PATH` | Where the hub serves it: `/timekeeper` |
| `STUDIO_GATEWAY_IPS` | The gateway's addresses, comma-separated (the shared Caddy: `172.31.250.2`) |
| `STUDIO_HUB_URL` | The hub's internal address, e.g. `http://studiohub-app:8090` |
| `STUDIO_APP_CREDENTIAL` | This install's credential for the hub's API |
| `TIMEKEEPER_BASE_URL` | The address people use, path included; `{account}` on a hosted hub |

StudioHub sets all of these when it installs Timekeeper. API keys still work, each for its own
account, through `/timekeeper/api/v1/`.

## Develop

Open the folder in VS Code and press **F5** (Run and Debug → Timekeeper). The first run makes
the Python environment and installs the web app's packages; then the server starts on port 8120,
rebuilds the web app as you save, and opens your browser. See [VS Code Setup.md](VS%20Code%20Setup.md).

| | |
|---|---|
| `server/` | Python 3.12, FastAPI, SQLite (no ORM), numbered SQL migrations. API docs at `/api/docs`. |
| `web/` | Preact and TypeScript, built with esbuild. |
| `install/` | The one-line installer (Docker, Caddy, backups). |
| `docs/` | The user guide, API and webhooks, hosting, and the design document. |

Checks, as on GitHub: `cd server && ruff check . && mypy && pytest -q`, and
`cd web && npm run typecheck && npm test && npm run build`. Browser tests: `pytest -m e2e`.

## Licence

MIT. Timekeeper's scheduling engine is ported from [Cal.diy](https://github.com/calcom/cal.diy)
(MIT); see [NOTICE.md](NOTICE.md).
