-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/003_bookings.sql
--
-- 003: booking types, customers and bookings.
--
-- A trigger refuses any booking that overlaps another active booking for the same person. The
-- booking code checks first, inside a write transaction; the trigger is the safety net if that
-- code is ever wrong. Times are stored as fixed-width UTC text, so text comparison is time order.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

CREATE TABLE booking_types (
    id                TEXT PRIMARY KEY,
    user_id           TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    slug              TEXT NOT NULL,
    name              TEXT NOT NULL,
    description       TEXT NOT NULL DEFAULT '',
    colour            TEXT NOT NULL DEFAULT '#2f7a68',
    duration          INTEGER NOT NULL CHECK (duration BETWEEN 5 AND 720),
    durations         TEXT NOT NULL DEFAULT '[]',     -- JSON: other lengths customers may choose
    location_kind     TEXT NOT NULL DEFAULT 'in_person'
                      CHECK (location_kind IN ('in_person', 'phone', 'jitsi', 'url', 'ask')),
    location_value    TEXT NOT NULL DEFAULT '',       -- address, phone number or meeting address
    phone_direction   TEXT NOT NULL DEFAULT 'we_call' CHECK (phone_direction IN ('we_call', 'they_call')),
    buffer_before     INTEGER NOT NULL DEFAULT 0,
    buffer_after      INTEGER NOT NULL DEFAULT 0,
    min_notice        INTEGER NOT NULL DEFAULT 240,   -- minutes
    max_days_ahead    INTEGER NOT NULL DEFAULT 60,
    slot_interval     INTEGER,                        -- minutes; NULL: the duration
    daily_cap         INTEGER,
    schedule_id       TEXT REFERENCES schedules (id) ON DELETE SET NULL,  -- NULL: their default
    requires_approval INTEGER NOT NULL DEFAULT 0,
    questions         TEXT NOT NULL DEFAULT '[]',     -- JSON: extra questions on the booking form
    instructions      TEXT NOT NULL DEFAULT '',       -- shown after booking and in the confirmation
    form_link         TEXT NOT NULL DEFAULT '',       -- a FormStudio form to fill in beforehand
    newsletter        INTEGER NOT NULL DEFAULT 0,     -- offer a Campaign newsletter sign-up
    reminders         TEXT NOT NULL DEFAULT '[1440]', -- JSON: minutes before, for reminder emails
    allow_cancel      INTEGER NOT NULL DEFAULT 1,
    allow_reschedule  INTEGER NOT NULL DEFAULT 1,
    change_notice     INTEGER NOT NULL DEFAULT 1440,  -- minutes: customers can't change later than this
    active            INTEGER NOT NULL DEFAULT 1,
    hidden            INTEGER NOT NULL DEFAULT 0,     -- bookable by its link, not listed on the page
    position          INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    UNIQUE (user_id, slug)
);

-- A person's limit on bookings a day, across all their types.
ALTER TABLE users ADD COLUMN daily_cap INTEGER;

CREATE TABLE customers (
    id         TEXT PRIMARY KEY,
    email      TEXT NOT NULL UNIQUE,          -- normalised to lower case
    name       TEXT NOT NULL,
    phone      TEXT NOT NULL DEFAULT '',
    time_zone  TEXT NOT NULL DEFAULT '',
    notes      TEXT NOT NULL DEFAULT '',      -- for the team only
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE bookings (
    id             TEXT PRIMARY KEY,
    type_id        TEXT REFERENCES booking_types (id) ON DELETE SET NULL,
    user_id        TEXT NOT NULL REFERENCES users (id),
    customer_id    TEXT NOT NULL REFERENCES customers (id),
    title          TEXT NOT NULL,             -- the type's name when booked
    start_utc      TEXT NOT NULL,
    end_utc        TEXT NOT NULL,
    buffer_before  INTEGER NOT NULL DEFAULT 0,
    buffer_after   INTEGER NOT NULL DEFAULT 0,
    status         TEXT NOT NULL DEFAULT 'confirmed'
                   CHECK (status IN ('pending', 'confirmed', 'cancelled', 'declined', 'no_show')),
    location_kind  TEXT NOT NULL,
    location_value TEXT NOT NULL DEFAULT '',
    customer_tz    TEXT NOT NULL DEFAULT 'UTC',
    answers        TEXT NOT NULL DEFAULT '[]', -- JSON: [{label, answer}]
    staff_notes    TEXT NOT NULL DEFAULT '',
    manage_token   TEXT NOT NULL UNIQUE,      -- the customer's private link to change or cancel
    created_by     TEXT NOT NULL DEFAULT 'customer',  -- 'customer', a user id, or 'api:<key>'
    cancel_reason  TEXT NOT NULL DEFAULT '',
    cancelled_by   TEXT,
    sequence       INTEGER NOT NULL DEFAULT 0, -- bumped on every change, for calendar files
    newsletter     INTEGER NOT NULL DEFAULT 0, -- the customer asked to join the newsletter
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    CHECK (end_utc > start_utc)
);
CREATE INDEX bookings_by_user_time ON bookings (user_id, start_utc);
CREATE INDEX bookings_by_time ON bookings (start_utc);
CREATE INDEX bookings_by_customer ON bookings (customer_id);
CREATE INDEX bookings_by_status ON bookings (status);

CREATE TRIGGER bookings_no_overlap_insert
BEFORE INSERT ON bookings
WHEN NEW.status NOT IN ('cancelled', 'declined')
BEGIN
    SELECT RAISE(ABORT, 'booking overlaps another booking')
    WHERE EXISTS (
        SELECT 1 FROM bookings
        WHERE user_id = NEW.user_id
          AND status NOT IN ('cancelled', 'declined')
          AND start_utc < NEW.end_utc
          AND end_utc > NEW.start_utc
    );
END;

CREATE TRIGGER bookings_no_overlap_update
BEFORE UPDATE OF start_utc, end_utc, status, user_id ON bookings
WHEN NEW.status NOT IN ('cancelled', 'declined')
BEGIN
    SELECT RAISE(ABORT, 'booking overlaps another booking')
    WHERE EXISTS (
        SELECT 1 FROM bookings
        WHERE user_id = NEW.user_id
          AND id != NEW.id
          AND status NOT IN ('cancelled', 'declined')
          AND start_utc < NEW.end_utc
          AND end_utc > NEW.start_utc
    );
END;
