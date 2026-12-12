# Bookings — Rename and Group Bookings

**Studio Apps** · getstudioapps.com
**Date:** 12 December 2026
**Status:** Agreed 12 December 2026 (open questions answered, §9)
**Replaces:** the "Not in 1.0: group events / classes with seats" line in `Timekeeper-design.md` §3 and §14

> Everything you need, nothing you don't.

---

## 1. Summary

Two changes, released one after the other:

1. **Timekeeper becomes Bookings.** Every other Studio app is named for what it does. "Timekeeper"
   suggests tracking hours, which is a separate app's job, and the name can go to that app later.
   The app is still in testing (0.16.3), so this is the cheapest the rename will ever be.
2. **Group bookings.** One session, many people: yoga and pilates classes, workshops, group
   training, tours, seminars. Each session has a number of places, a waitlist when it fills, and
   can come from a weekly timetable. This is what the yoga-studio demo (Swan River Yoga) needs, and
   what real studios would buy the app for.

One-to-one appointments keep working exactly as they do now.

---

## 2. The rename

### 2.1 What changes

| Thing | Now | After |
|---|---|---|
| Name in the app, emails, help, README | Timekeeper | **Bookings** |
| GitHub repo | `studioappsorg/timekeeper` | `studioappsorg/bookings` (GitHub redirects the old URLs) |
| Python package | `studioapps.timekeeper` | `studioapps.bookings` |
| Command | `timekeeper` | `bookings` |
| Environment variables | `TIMEKEEPER_*` | `BOOKINGS_*` |
| Image | `ghcr.io/studioappsorg/timekeeper` | `ghcr.io/studioappsorg/bookings` |
| App path | `/timekeeper` | `/bookings` |
| Install address | `getstudioapps.com/timekeeper` | `getstudioapps.com/bookings` |
| Data folder | `/data/<account>/timekeeper/timekeeper.db` | `/data/<account>/bookings/bookings.db` |
| Install folder | `/opt/studioapps/timekeeper` | `/opt/studioapps/bookings` |
| StudioHub catalog id | `timekeeper` | `bookings` |
| studio-checks `addresses.json` | `timekeeper` | `bookings`, with `timekeeper` retired |
| Hub events and actions | `booking.*` | unchanged (they already say what they are) |

### 2.2 Existing test installs

- On start, if `/data/<account>/bookings/` doesn't exist but `.../timekeeper/` does, the app moves
  the folder and renames the database file, then carries on. It writes one audit entry.
- For one release, `TIMEKEEPER_*` variables are still read if the `BOOKINGS_*` one isn't set, with a
  warning in the log. They're dropped in the release after.
- A self-hosted install on its own domain keeps its addresses (the app is at the root), so saved
  booking links keep working. Embed snippets with the old `data-timekeeper` attribute still work.
- Behind StudioHub, the hub redirects `/timekeeper/...` to `/bookings/...` for an app it knows
  was renamed (part of the `replaces` change below).
- The installer moves an install in `/opt/studioapps/timekeeper` to `/opt/studioapps/bookings`,
  and swaps the old command, daily backup and Caddy site for the new ones.
- StudioHub's catalog entry for Bookings says `replaces: "timekeeper"`, so an installed Timekeeper
  shows as "Renamed to Bookings: update" rather than as a second app. If the hub doesn't
  understand `replaces` yet, it gets added in the same catalog change.

### 2.3 Order

1. You rename the repo on GitHub (Settings → General → Repository name → `bookings`).
2. Bookings 0.17.0: the rename only, nothing else changes. Release it.
3. studio-checks: add `bookings`, retire `timekeeper`. Merge first.
4. StudioHub catalog: the `bookings` entry with `replaces`. Merge second.
5. Group bookings follow as 0.18.0 onwards (§5).

Keeping the rename in its own release means that if anything breaks on the test installs, we know
it was the rename and not the new features.

---

## 3. Group bookings: what people see

### 3.1 Words

| Word | Means |
|---|---|
| **Group** | A booking type where many people book the same session. Shown as "Group" in the app; the Owner can rename it (e.g. "Class", "Workshop", "Tour"), as with the `user` role. The examples below say "class" because they use the yoga studio. |
| **Session** | One class on one date and time, with its own team member, room and places. |
| **Timetable** | The weekly pattern sessions are made from: "Vinyasa, Mondays 6:00 am, Alex, Main studio". |
| **Place** | One person's spot in a session. |
| **Waitlist** | People waiting for a place in a full session, in order. |
| **Room** | Where a session runs, with how many it holds. Optional. |

### 3.2 For the business

- **Booking types** gets a choice at the first step: *One-to-one appointment* or *Group (several
  people at once)*. A group has a default number of places, whether it has a waitlist, and how
  long before the start people can cancel without it counting as late.
- **Timetable** (new tab under Availability): a week grid. Add a class at a time on a day, with
  its team member and room, starting from a date and optionally ending on one. The app makes the
  sessions from it as far ahead as the type's booking window.
- **A session** opens in a popup, with tabs:
  - *People*: who's booked, places left, the waitlist, and a roll call to tick off who came
    (or mark a no-show).
  - *Details*: change this session only: time, team member (cover), room, places, or cancel it.
  - *History*.
- **Cover:** changing the team member on one session emails everyone booked ("Change of
  teacher") if the business ticks "Let them know".
- **Cancelling a session** cancels every place in it and emails everyone, with an optional
  message.
- **Changing the timetable** asks: *From now on* (future sessions change; sessions with people
  booked are kept as they are and listed for you to check) or *Only new sessions*.
- **The week view** shows sessions as one block with a count ("14/20"), not one block per person.
- **Booking someone in** from the session's People tab: pick or add the customer, done. Staff
  may book past the limit (marked "over"), as staff can book outside hours now.
- **Report: Classes taught** (Bookings → Reports, or a button on a team member): sessions per
  team member for a period, with how many came. CSV download. This is what a studio pays its
  contract teachers from.

### 3.3 For customers

- `/book` shows a **Classes** tab alongside the team's appointments when the business has any:
  a week of sessions, day by day, each showing time, class, teacher and "6 places left",
  "Full: join the waitlist" or "Booked".
- Sessions are at `/book/session/<id>`. Choosing one goes straight to details (name, email, the type's questions) → confirm.
- `/book/classes/<type>` lists one class's sessions; the embed script takes it too, so Pages can
  show a timetable.
- The manage link cancels the place. Inside the cancel window it says the cancellation will be
  late, before they confirm.
- Each person books one place. Booking for a friend means booking again with the friend's name
  and email (see open question 2).

### 3.4 The waitlist

- When a session is full and the type has a waitlist, customers can join it. They get an email
  saying where they are in the line.
- When a place frees up, the first person on the waitlist is **moved in automatically** and
  emailed "You're in". If the session starts within the cancel window, they're offered the place
  instead and have until 1 hour before the start, or 2 hours after the email, whichever is
  sooner, to accept it from a link; then it goes to the next person.
- Staff can move someone up, down, or in.
- The waitlist closes when the session starts; anyone still on it is emailed that it didn't
  work out.

### 3.5 Late cancels and no-shows

- Each class type has a **cancel window** (default 12 hours). The existing `change_notice`
  setting becomes this for classes.
- A customer may still cancel inside the window if the type allows it; the place is recorded as
  **late cancel**.
- Roll call records **came** or **no-show**. Anyone left unticked an hour after the end stays as
  "booked" (not assumed either way).
- These statuses matter for class packs (§4) and show on the customer's record.

---

## 4. Class packs (credits)

Members sells class packs; Bookings spends them. Bookings keeps no payments and no balances.

- A class type can say **"Needs a class pack"**, and which pack products count (chosen from a
  list Members gives the hub).
- When someone books, Bookings asks Members through StudioHub: *does this email have a credit
  that covers this class on this date?* If yes, Members takes one credit and returns a receipt
  id, stored on the place.
- **Cancel in time:** Bookings tells Members to give the credit back. **Late cancel or
  no-show:** it doesn't.
- No credit: the booking page says so and links to the pack's page in Members.
- **Without Members, or outside StudioHub,** "Needs a class pack" isn't offered, and classes are
  booked freely (pay at the door, or free).
- If Members can't be reached, the booking is refused with "Try again in a minute": a place is
  never given without a credit being taken.

This needs a small credits contract in Members (balance, take, give back) and two hub routes.
It's the last step (G6) so the rest of group bookings can be used and tested without it.

---

## 5. Data

### 5.1 New and changed tables (migration 009 onwards)

```
booking_types   + kind            'appointment' | 'group'          (default 'appointment')
                + capacity        places per session (classes)
                + waitlist        0/1
                + needs_pack      0/1, + pack_products JSON

rooms           id, name, capacity, position, active

timetable       id, type_id, user_id, room_id, weekday, start_min, duration,
                capacity (NULL: the type's), starts_on, ends_on (NULL: no end), active

group_sessions  id, type_id, timetable_id (NULL: one-off), user_id, room_id,
                start_utc, end_utc, capacity, status 'scheduled'|'cancelled',
                changed 0/1 (edited away from its timetable row), note, created_at, updated_at

bookings        + session_id      (NULL for appointments)
                + status gains    'waitlisted', 'offered', 'late_cancel', 'attended'
                + wait_position, offer_expires_utc, credit_ref
```

- The table is `group_sessions`, since `sessions` already holds sign-in sessions.
- A class place **is a row in `bookings`** with a `session_id`. Customers, answers, manage links,
  emails, the outbox, webhooks, the audit log and the hub actions all keep working, because they
  already work on bookings.
- The **session** is what takes up the team member's and room's time. The existing no-overlap
  trigger changes to: one person can't have two appointments or sessions at the same time,
  places in a session don't count against it, and a room can't hold two sessions at once.
- **Places can never go over capacity.** Same method as double-booking today: `BEGIN IMMEDIATE`,
  count confirmed places, insert; and a trigger that refuses an insert past capacity unless the
  row is marked `over` by staff.
- Timetable rows live in `timetable`; a date the worker couldn't make is kept in `timetable_skips`
  so it's shown once, not retried every few seconds.
- **Sessions are made ahead, not on the fly.** The worker keeps sessions made up to each type's
  booking window from the timetable. A session is a real row, so cover, moving one week, or
  cancelling one week is just editing that row. Bank holidays and leave: a session on a date the
  team member has leave is made, flagged "Needs cover", and shown on the home page.

### 5.2 Times

Timetable times are wall-clock in the business's time zone, like schedule hours, so "6:00 am
Monday" stays 6:00 am across daylight saving changes.

---

## 6. Hub, API and other apps

- **Events:** `booking.created`, `booking.cancelled` carry `session` when it's a class place.
  New: `session.cancelled`, `session.changed`, `booking.attended`, `booking.no_show`,
  `waitlist.moved_in`.
- **Actions:** `booking.create` takes `session_id`. New: `session.cancel`.
- **REST:** `/api/v1/sessions` (list, read, change, cancel), `/api/v1/timetable`,
  `/api/v1/rooms`, `/api/v1/sessions/{id}/places`. OpenAPI docs updated.
- **Pages:** a Timetable section reading the public sessions endpoint (built in Pages, later).
- **Contact:** customer records already go there; class history shows on the contact's timeline
  through the existing events.
- **Members:** §4.
- **Notifications through the hub** (and Campaign's Notifications): place booked, place
  cancelled, late cancel, waitlist joined, you're in, place offered, offer expired, session
  cancelled, change of teacher, reminder.

---

## 7. Not in this work

- Booking several places at once for other people (see open question 2).
- Recurring bookings for customers ("every Monday 6 am"); they book each week.
- Courses that must be booked as a whole block (e.g. a 6-week beginners' course). Worth doing
  next, since Members already has courses.
- Payments of any kind (decided: Ledger and Members only).
- Equipment or resource booking (bikes, reformers), seat maps.

---

## 8. Iteration plan

| Version | Delivers |
|---|---|
| **0.17.0** ✓ | Rename to Bookings (§2). Folder move, old variables and addresses still work. Catalog and studio-checks entries |
| **0.18.0** G1 ✓ | Class booking types, rooms, one-off sessions made by hand, places with capacity check and trigger, week view counts, session popup (People, Details, History) |
| **0.19.0** G2 ✓ | Timetable, sessions made ahead by the worker, cover, cancelling and moving one session, timetable changes, "Needs cover" |
| **0.20.0** G3 ✓ | Public Classes tab and per-class page, embed, booking a place, manage link, class emails |
| **0.21.0** G4 | Waitlist (auto move in, offers), cancel window and late cancels, roll call, no-shows |
| **0.22.0** G5 | Classes taught report and CSV, hub events and actions, REST endpoints, docs and help, How To panels |
| **0.23.0** G6 | Class packs with Members (§4); a Members release alongside |

Each version: its own branch and pull request, tests passing (including a concurrency test that
fires many bookings at the last place and gets exactly one), then you run Release.

---

## 9. Decisions (12 December 2026)

| Question | Decision |
|---|---|
| Class packs | Build the Members link now, as G6 |
| Bringing a friend | One place per booking |
| Waitlist inside the cancel window | Offer the place with a deadline |
| Unticked roll call | Left as booked |
| Default word | **Group** (the Owner can rename it, e.g. to Class) |

### The questions as asked

1. **Class packs:** build the Members link now as G6, or stop after G5 and do it with the Members
   work for the demo? *Suggested: G6 now, so the yoga demo works end to end.*
2. **Bringing a friend:** one place per booking (suggested), or let a customer book up to N
   places in one go?
3. **Waitlist inside the cancel window:** move in automatically and let them cancel (simpler,
   but people get a place they may not want at short notice), or offer it with a deadline
   (suggested)?
4. **Unticked roll call:** leave as booked (suggested), or count as came after the session ends?
5. **Word for "Class"** in the app by default: Class (suggested), Session, or Group?
