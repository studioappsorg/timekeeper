# Changelog

## 1.0.0 (2026-11-25)

- Hardening: daylight-saving and time-zone tests through the booking page, hosted-mode tests,
  private addresses refused on hosted installs, browser smoke test, documentation.
- Hosted mode: one install serving many accounts at `<account>.getstudioapps.com/booking`,
  each in its own folder; `bookingstudio account create | list | delete`.

## 0.10.0

- One-line installer (Docker, Caddy, daily backups), backup and CSV export, first-run welcome
  steps, help, phone layout.

## 0.9.0

- API keys, signed webhooks, MailStudio newsletter sign-ups, own Jitsi server, Sign in with Studio.

## 0.8.0

- Connected calendars (iCal address or CalDAV), private calendar feeds, Jitsi rooms, embed script.

## 0.7.0

- Customer manage links (move, cancel, add to calendar), approvals, week and list views, booking
  detail, booking for customers, customers with notes and removal of personal details.

## 0.6.0

- Outbox and background worker; confirmation, reminder and team emails with calendar files;
  rewordable messages; retries.

## 0.3.0 – 0.5.0

- Scheduling engine ported from Cal.diy with its tests; schedules, overrides and time off; booking
  types; public booking pages; atomic booking with an overlap trigger.

## 0.1.0 – 0.2.0

- Foundation on the Studio Apps stack; owner setup, login with emailed two-factor codes, password
  resets, team and roles, organisation and email settings, audit log.
