# Timekeeper — Design Document

> **Note (12 Dec 2026):** Timekeeper was renamed **Bookings** in 0.17.0. This document is kept as it was written; see `Bookings-rename-and-group-bookings.md`.

**Studio Apps** · getstudioapps.com
**Date:** 25 November 2026
**Version:** 1.2 (revised to the Studio Apps approach; replaces "Architecture and Development Decisions" v1.0)
**Status:** Approved; built to 1.0 (see section 16 for decisions made while building)
**Licence:** MIT

> Everything you need, nothing you don't.

---

## 1. Summary

Timekeeper is an open-source appointment booking app in the Studio Apps family. A business publishes its availability, and customers book, reschedule or cancel through a public booking page without creating an account.

It is built the same way as Campaign, Ledger, FormStudio and AstrologyStudio: one Python API, one Preact web app, SQLite files for data, one Docker image, one-line installer, and a VS Code setup where you press play and the app runs.

Cal.diy is used as a **reference implementation**, not a codebase to strip down. Its scheduling rules and test cases are ported to Python; its React/Next.js/Prisma stack is not carried over at all.

---

## 2. What changed from v1.0

| Area | v1.0 said | v1.1 says | Why |
|---|---|---|---|
| Use of Cal.diy | Fork it and progressively replace its stack | Study it; port the slot engine and its tests to Python | Cal.diy is a TypeScript monorepo (Next.js, tRPC, Prisma). Nothing in it runs on a Python/Preact stack, so "progressive replacement" is really a rewrite while carrying a large fork. Porting the parts that matter is faster and leaves no dead code. |
| Frontend | Vanilla TypeScript | **Preact** (+ TypeScript), built with esbuild | Same as every other Studio app; shared toolbar, theming and components. |
| Backend | Python, unspecified | **Python + FastAPI**, OpenAPI docs, ruff, mypy, pytest | Studio Apps standard. |
| Database | SQLite or MySQL chosen at install | **SQLite only** | Studio Apps keep user data in SQLite files. One engine means one set of locking rules, one test matrix, no install-time question. MySQL stays a possible scale-out option later, not a v1 feature. |
| Data access | SQLAlchemy + Alembic | Plain SQL with a thin data layer; numbered SQL migration files run at startup | Matches Campaign (no ORM). Fewer dependencies; migrations still versioned. |
| Server | Gunicorn + Nginx | **Uvicorn inside Docker, Caddy in front** (automatic HTTPS) | Studio Apps installer pattern. The installer puts the app behind the server's shared Caddy (studio-edge), as the other Studio apps' do. |
| Deployment | Unspecified | Docker image on **GHCR** built by GitHub Actions on release tags; one-line installer | Same as AstrologyStudio. |
| Desktop | Electron where required | Not planned | Booking is inherently a server-side, public-facing app. |
| Auth | "Standard Studio Apps auth" | Local login with emailed 2FA code; **StudioHub** sign-in on hosted and when installed | Matches the current Studio Apps sign-in decisions. |
| Roles | Admin / employee / other | **Owner** and **User** | Same two roles as Campaign and Ledger. |
| Hosted tenancy | Undetermined, MySQL proposed | One shared install; each account's data in `/data/<account>/booking/` | Already decided for Studio Apps hosting. Resolves an open item. |
| Shared packages | Eight provisional packages (Core, DB, Auth, Mail…) | Use **studio-kit** where it exists; otherwise keep code in the app | Avoids building a framework before a second app needs each piece. |
| Background work | Undetermined | In-process worker reading an **outbox table** in SQLite | Same idea as Campaign's crash-safe sending queue; no Redis, no Celery. |
| Calendar sync | Google, Microsoft, Apple, CalDAV, iCal all aimed for | v1: built-in calendar, **ICS feed out**, **ICS/CalDAV busy-time in**. Google and Microsoft 365 after 1.0 | Google/Microsoft need OAuth clients that every self-hoster would have to register. That is exactly the setup barrier Studio Apps is trying to remove. |
| Video | Zoom, Meet, Teams, Jitsi | v1: **Jitsi link** (generated, no API), phone, in person, custom URL | Zoom/Meet/Teams need OAuth apps for the same reason. |
| Process | Six stages | **0.1–1.0 iteration plan**, version branches, tagged releases | How the other Studio apps are built. |
| Name | "Booking Studio" | **Timekeeper** (one word); `timekeeper` in code | Matches Campaign naming. |

---

## 3. Goals and non-goals

### Goals

- A small business can install it, set its hours and share a booking link in **under 10 minutes**.
- Customers book in a few taps on a phone, with no account.
- Double bookings are impossible, even under simultaneous requests.
- Time zones and daylight saving changes are handled correctly.
- It works with no external calendar or video service connected.

### Not in 1.0

- Payments and deposits.
- Round-robin or pooled team booking.
- Group events / classes with seats (a candidate for 1.x).
- SMS reminders.
- Workflow automation, analytics dashboards, integration marketplace.
- Google Calendar and Microsoft 365 two-way sync (planned for 1.x).
- Native mobile apps.

---

## 4. Cal.diy as a reference

Cal.diy is MIT-licensed (Cal.com moved it from AGPL 3.0 to MIT in April 2026), so porting its logic into an MIT app is clean. Ported files keep a header crediting Cal.com, Inc. and the original MIT notice, and `NOTICE.md` lists what was ported.

The upstream README states that Cal.diy is recommended for personal, non-production use. That is a reason not to inherit its code wholesale, and to treat the ported engine as our code: our tests, our review.

**Take from Cal.diy**

- The slot-generation approach: working hours → date overrides → busy times → buffers → minimum notice → booking window → slot interval.
- Its test cases for availability, overrides and DST edges (rewritten as pytest cases).
- Booking-page flow and field ideas (reference only, not UI code).
- The list of booking questions and event-type settings worth keeping.

**Leave behind**

- Everything Next.js, tRPC, Prisma, Turborepo, the app store framework.
- Teams/organisations hierarchy, routing forms, workflows, insights.

---

## 5. Architecture

```
            ┌──────────────── Caddy (HTTPS) ────────────────┐
            │                                               │
  /book/…  ─┤   Timekeeper container                      │
  /app/…   ─┤   ├─ FastAPI  (REST API + serves web build)   │
  /api/…   ─┤   ├─ Worker   (outbox: email, reminders, sync)│
            │   └─ /data/<account>/booking/booking.db        │
            └───────────────────────────────────────────────┘
```

- **One process, one container.** The API and the background worker run together; the worker is an asyncio task started with the app.
- **The API is the app.** All behaviour lives in the API; the web app is a client of it. Booking pages are rendered by the same Preact build (public routes, no login).
- **Scheduling engine** is a pure Python module (`studioapps.timekeeper.engine`) with no database or web imports. It takes rules and busy times in, and returns slots. This makes it testable in isolation and reusable by other Studio apps later.

### Repository layout (proposed)

```
timekeeper/
  server/   timekeeper/ (api, engine, store, worker, mail)  tests/
  web/      src/ (app, booking-page, components)  tests/
  install/  install.sh  Caddyfile.template
  docs/
  .vscode/  launch.json  tasks.json
  NOTICE.md  LICENSE
```

Repo: `studioappsorg/timekeeper`. Installer: `curl -fsSL https://getstudioapps.com/timekeeper | sudo bash`.

### Developer experience

As with the other Studio apps, VS Code's **Run and Debug → play** builds the web app, starts the API with a local data folder and a mail catcher, and opens the browser. No second terminal.

---

## 6. Data

### 6.1 Ownership

- The **account** (organisation) owns the data. A sole trader is an account with one user.
- The **user** is who signs in and what permissions apply to.
- Each account is one SQLite file: `/data/<account>/booking/booking.db`. Self-hosted installs use the same layout with a single account.
- Backup, export and deletion work per account by copying or removing that folder.
- When a user leaves, their bookings stay with the account and can be reassigned.

### 6.2 Core tables

| Table | Holds |
|---|---|
| `users` | Team members, role, time zone, public slug |
| `schedules` | Named weekly hours per user (e.g. "Standard", "Summer") |
| `schedule_rules` | Day of week, start, end (local time) |
| `date_overrides` | Specific dates: closed, or different hours |
| `blocks` | Manual blocked periods, leave, holidays |
| `booking_types` | Name, duration, location type, buffers, notice, window, daily cap, questions, confirmation mode |
| `bookings` | Type, user, customer, start/end (UTC), status, answers (JSON), manage token |
| `calendar_sources` | ICS/CalDAV feeds read for busy times |
| `busy_times` | Busy periods read from those feeds (times only) |
| `customers` | Name, email (unique), phone, notes |
| `webhooks`, `api_keys` | Integrations |
| `outbox` | Pending emails, reminders and webhook calls with retry state |
| `audit_log` | Who changed what, when |
| `settings` | Branding, SMTP, defaults |
| `schema_migrations` | Migration level |

### 6.3 Time

- All instants stored in **UTC**; rules stored as **local times with an IANA time zone** (Python `zoneinfo`).
- Slots are generated in the user's time zone and converted to the customer's for display. This is what keeps "9am every Monday" correct across DST.

### 6.4 SQLite settings

WAL mode, foreign keys on, busy timeout ~5s, short write transactions, indexes on `(user_id, start_utc)` and `(status)`. Online backup through SQLite's backup API, never a plain file copy while running.

---

## 7. Preventing double bookings

This is the one place correctness is non-negotiable.

1. The customer's chosen slot is re-checked on submit; displayed availability is never trusted.
2. The insert runs inside **`BEGIN IMMEDIATE`**, which takes SQLite's write lock up front, so two bookings for the same account cannot be validated at the same time.
3. Inside that transaction: re-run the engine for that user and slot, check overlaps (including buffers), check the daily cap, then insert.
4. A **trigger** on `bookings` rejects any insert or update that overlaps an active booking for the same user. This is the safety net if application code is ever wrong.
5. On conflict the customer sees "That time was just taken" with the next available times.

Because each account has its own database file, one busy account cannot hold the lock for another.

Tests include a concurrency test that fires many simultaneous requests at one slot and asserts exactly one booking.

---

## 8. Features (1.0)

### 8.1 Availability

- Weekly hours with multiple periods per day; several named schedules per user.
- Date overrides, leave and holidays, manual blocks.
- Minimum notice, maximum days ahead, buffers before/after, daily cap, slot interval.

### 8.2 Booking types

- Name, description, colour, duration (one or a choice of several).
- Location: in person (address), phone (who calls whom), Jitsi (link generated per booking), custom URL.
- Booking questions: name and email always; extra fields text/choice/checkbox, required or optional.
- Instant confirmation, or "requires approval".
- Per-type overrides of notice, window, buffers and schedule.

### 8.3 Public booking page

- `/book` lists everyone; `/book/<user>` lists that user's types; `/book/<user>/<type>` goes straight to one. The account comes from the address (its subdomain on hosted), so it never appears in the path.
- Flow: type → date → time → details → confirm → confirmation page with add-to-calendar (.ics).
- Time zone auto-detected, with a picker.
- Each booking has a private **manage link** (long random token) to reschedule or cancel within the rules.
- Embeddable on a website via a small script tag or iframe.
- Phone-first layout; uses the account's logo and accent colour.
- Shows only what's needed: free times, the user's public name, the type details. Never other bookings or private events.

### 8.4 Bookings (staff side)

- Calendar view (day/week) and list view; filter by user and status.
- Create, move, cancel, and mark no-show; approve or decline pending requests.
- Owners see everyone; Users see their own unless granted wider view.

### 8.5 Notifications

- Sent through the **owner's SMTP setting** in Settings (works with Postmark, SMTP2GO, Mailgun, AuthSMTP or any SMTP server).
- Customer: confirmation, reschedule, cancellation, reminder(s).
- Staff: new booking, change, cancellation, pending approval.
- Each email carries an .ics attachment so the booking lands in any calendar.
- Basic template editor for subject and body with account branding.
- Queued through the outbox, never sent inside the booking transaction; retries with backoff.

### 8.6 Calendars

- **Out:** a private ICS feed per user (and per account) that Google, Outlook or Apple Calendar can subscribe to.
- **In:** read-only ICS or CalDAV URLs whose events count as busy; refreshed by the worker every few minutes and cached.
- Google and Microsoft 365 direct sync deferred to 1.x (see section 2).

---

## 9. Sign-in and permissions

- **Self-hosted:** local username/password with emailed 5–6 digit 2FA code, as in Ledger. If StudioHub is installed on the server, "Sign in with Studio" is available and local login keeps working.
- **Hosted:** StudioHub is the only login; `mycompany.getstudioapps.com/timekeeper` opens the app.
- **Roles:** Owner (settings, SMTP, users, all bookings) and User (own availability, types and bookings).
- **Customers** never sign in. Abuse protection on public routes: rate limits per IP, a honeypot field, optional email verification for bookings on a type.
- Every app includes the Studio Apps app switcher when StudioHub is present.

---

## 10. Interface

Follows the Studio Apps UI rules:

- Logo top left; one horizontal top toolbar reaching every section on every screen.
- Ledger's light (linen) and dark (navy) colours; light/dark toggle.
- Sections: **Bookings · Availability · Booking types · Customers · Settings · Help**.
- Everything visible, nothing buried; first-run wizard: your time zone → your hours → your first booking type → your link.

---

## 11. API and integrations

- REST API under `/api/v1`, documented with OpenAPI; API keys per account for integrations.
- Outgoing **webhooks** (booking created/changed/cancelled) via the outbox.
- Studio Apps connections, all optional and all over the API:

| App | Connection |
|---|---|
| Campaign | Optionally add a customer as a subscriber on booking (uses Campaign's add-subscriber endpoint) |
| Ledger | Optionally create a task or draft invoice line for a completed booking |
| FormStudio | A form can link to a booking page; a booking can link to a pre-appointment form |
| AstrologyStudio | Consultation booking types; birth details captured as booking questions |
| StudioHub | Sign-in, user provisioning, app switcher |
| DashboardStudio (future) | Booking counts and utilisation |

No app reads another app's database, and Timekeeper works fully on its own.

---

## 12. Hosting

- One shared Timekeeper install serves all hosted accounts; each request is scoped to the account from the URL and session, and the store layer opens only that account's database file.
- Isolation is physical (separate files), not just a `WHERE account_id =` filter.
- If capacity ever outgrows SQLite, the path is managed MySQL behind the same store layer. That is not built in 1.0.
- Hosted limits (booking types, users, monthly bookings) are still to be decided.

---

## 13. Iteration plan

| Version | Delivers |
|---|---|
| 0.1 | Repo, FastAPI + Preact skeleton, Docker, VS Code play-to-run, migrations, account folder layout |
| 0.2 | Users, Owner/User roles, local login with emailed 2FA, settings, SMTP setting |
| 0.3 | Scheduling engine ported from Cal.diy with its tests; schedules, overrides, blocks |
| 0.4 | Booking types, booking questions |
| 0.5 | Public booking page, atomic booking (section 7), concurrency test |
| 0.6 | Outbox worker; confirmation, reminder and staff emails with .ics |
| 0.7 | Manage links: reschedule and cancel; approval flow; staff calendar and list views |
| 0.8 | ICS feed out, ICS/CalDAV busy-time in, Jitsi links, embed script |
| 0.9 | REST API keys, webhooks, Studio Apps integrations, StudioHub sign-in |
| 0.10 | Installer, backup/export, first-run wizard, branding, phone layout |
| 1.0 | Hardening: DST and time-zone test suite, security review of public routes, hosted mode, docs |

Each iteration ends on a version branch, merged to main, tagged, with tests passing.

---

## 14. Decisions

| Decision | Outcome |
|---|---|
| Group/class bookings (seats) in 1.0? | No; first candidate for 1.1 |
| Customer records | Simple `customers` table, keyed by email, mappable to a shared contacts layer later |
| Default reminder timing | 24 hours before; a second reminder can be added |
| Installer domain | `getstudioapps.com/timekeeper` |
| Hosted usage limits | Still to decide before hosted launch |
| Google/Microsoft sync design | Revisit after 1.0; likely hosted-first, using one Studio Apps OAuth client |

---

## 15. Principles

1. Simple over clever.
2. Open standards (ICS, CalDAV, SMTP, REST) over vendor APIs.
3. The account owns its data; it can be exported or deleted as one folder.
4. Every app installs and runs on its own.
5. Nothing to install beyond the one-line installer.
6. Same stack, same look, same habits across Studio Apps.
7. Borrow proven logic; don't inherit someone else's architecture.
8. Secure and private by default, especially on public pages.

## 16. Decisions made while building (0.1–1.0)

| Area | Decision |
|---|---|
| Build | esbuild (as the other Studio apps) rather than Vite |
| Answers | Stored as JSON on the booking, with each question's label, so they read correctly after the type changes |
| Staff bookings | May skip required questions and book outside published hours (`force`), never on top of another booking |
| Buffers | Need only be clear of other appointments, not inside working hours (as Cal.diy) |
| Email not set up | Notifications are let go rather than queued, so old confirmations aren't sent once email is set up |
| Calendars | Times only are stored; repeating events expanded; free, cancelled and Timekeeper's own events ignored |
| Sign in with Studio | OpenID Connect with PKCE; role from the groups claim on every sign-in; first sign-in adds the person. SCIM provisioning not yet built |
| Ledger | Through webhooks until it has a create-task endpoint |
| Campaign | Its contacts API, only for customers who tick the box, with consent recorded |
| Hosted safety | Addresses for webhooks, calendars and Campaign must be public on hosted installs |
| Leaving | Switching someone off keeps their bookings; an owner moves upcoming ones with Move → With |

---

*Timekeeper — by Studio Apps. Everything you need, nothing you don't.*
