-- Bookings ·
-- server/studioapps/bookings/migrations/009_groups.sql
--
-- 009: group bookings. A booking type can be a group (a class, workshop or tour): many people
-- book the same session. A session is one group on one date, with its own team member, room
-- and number of places. A place is a row in `bookings` with a session_id, so customers,
-- answers, manage links, emails, webhooks and the history all work as they do for appointments.
--
-- Who takes up time:
--   * an appointment takes its team member's time (as before);
--   * a session takes its team member's time and its room's;
--   * a place takes nobody's: it's inside its session.
-- Triggers refuse overlaps between a person's appointments and sessions, two sessions in one
-- room, and a place past the session's limit (unless staff marked it `over`). The code checks
-- first, inside a write transaction; the triggers are the safety net.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

ALTER TABLE booking_types ADD COLUMN kind TEXT NOT NULL DEFAULT 'appointment'
    CHECK (kind IN ('appointment', 'group'));
ALTER TABLE booking_types ADD COLUMN capacity INTEGER NOT NULL DEFAULT 10 CHECK (capacity BETWEEN 1 AND 1000);
ALTER TABLE booking_types ADD COLUMN waitlist INTEGER NOT NULL DEFAULT 1;

CREATE TABLE rooms (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    capacity   INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 1000),
    position   INTEGER NOT NULL DEFAULT 0,
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE group_sessions (
    id             TEXT PRIMARY KEY,
    type_id        TEXT REFERENCES booking_types (id) ON DELETE SET NULL,
    user_id        TEXT NOT NULL REFERENCES users (id),
    room_id        TEXT REFERENCES rooms (id) ON DELETE SET NULL,
    title          TEXT NOT NULL,                -- the type's name when made
    start_utc      TEXT NOT NULL,
    end_utc        TEXT NOT NULL,
    capacity       INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 1000),
    status         TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'cancelled')),
    location_kind  TEXT NOT NULL,
    location_value TEXT NOT NULL DEFAULT '',     -- one address or meeting link for everyone
    note           TEXT NOT NULL DEFAULT '',     -- for the team
    cancel_reason  TEXT NOT NULL DEFAULT '',
    created_by     TEXT NOT NULL,
    sequence       INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    CHECK (end_utc > start_utc)
);
CREATE INDEX sessions_by_time ON group_sessions (start_utc);
CREATE INDEX sessions_by_user_time ON group_sessions (user_id, start_utc);
CREATE INDEX sessions_by_room_time ON group_sessions (room_id, start_utc);

ALTER TABLE bookings ADD COLUMN session_id TEXT REFERENCES group_sessions (id);
ALTER TABLE bookings ADD COLUMN over INTEGER NOT NULL DEFAULT 0;  -- staff booked past the limit
CREATE INDEX bookings_by_session ON bookings (session_id);

-- Appointments: as in 003, but places don't count, and a session takes the person's time too.
DROP TRIGGER bookings_no_overlap_insert;
DROP TRIGGER bookings_no_overlap_update;

CREATE TRIGGER bookings_no_overlap_insert
BEFORE INSERT ON bookings
WHEN NEW.status NOT IN ('cancelled', 'declined') AND NEW.session_id IS NULL
BEGIN
    SELECT RAISE(ABORT, 'booking overlaps another booking')
    WHERE EXISTS (
        SELECT 1 FROM bookings
        WHERE user_id = NEW.user_id AND session_id IS NULL
          AND status NOT IN ('cancelled', 'declined')
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    ) OR EXISTS (
        SELECT 1 FROM group_sessions
        WHERE user_id = NEW.user_id AND status = 'scheduled'
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    );
END;

CREATE TRIGGER bookings_no_overlap_update
BEFORE UPDATE OF start_utc, end_utc, status, user_id ON bookings
WHEN NEW.status NOT IN ('cancelled', 'declined') AND NEW.session_id IS NULL
BEGIN
    SELECT RAISE(ABORT, 'booking overlaps another booking')
    WHERE EXISTS (
        SELECT 1 FROM bookings
        WHERE user_id = NEW.user_id AND session_id IS NULL AND id != NEW.id
          AND status NOT IN ('cancelled', 'declined')
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    ) OR EXISTS (
        SELECT 1 FROM group_sessions
        WHERE user_id = NEW.user_id AND status = 'scheduled'
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    );
END;

-- Sessions: not on top of the person's appointments or other sessions, nor another session in
-- the same room.
CREATE TRIGGER sessions_no_overlap_insert
BEFORE INSERT ON group_sessions
WHEN NEW.status = 'scheduled'
BEGIN
    SELECT RAISE(ABORT, 'session overlaps another booking')
    WHERE EXISTS (
        SELECT 1 FROM bookings
        WHERE user_id = NEW.user_id AND session_id IS NULL
          AND status NOT IN ('cancelled', 'declined')
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    ) OR EXISTS (
        SELECT 1 FROM group_sessions
        WHERE user_id = NEW.user_id AND status = 'scheduled'
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    );
    SELECT RAISE(ABORT, 'room is in use')
    WHERE NEW.room_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM group_sessions
        WHERE room_id = NEW.room_id AND status = 'scheduled'
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    );
END;

CREATE TRIGGER sessions_no_overlap_update
BEFORE UPDATE OF start_utc, end_utc, status, user_id, room_id ON group_sessions
WHEN NEW.status = 'scheduled'
BEGIN
    SELECT RAISE(ABORT, 'session overlaps another booking')
    WHERE EXISTS (
        SELECT 1 FROM bookings
        WHERE user_id = NEW.user_id AND session_id IS NULL
          AND status NOT IN ('cancelled', 'declined')
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    ) OR EXISTS (
        SELECT 1 FROM group_sessions
        WHERE user_id = NEW.user_id AND status = 'scheduled' AND id != NEW.id
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    );
    SELECT RAISE(ABORT, 'room is in use')
    WHERE NEW.room_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM group_sessions
        WHERE room_id = NEW.room_id AND status = 'scheduled' AND id != NEW.id
          AND start_utc < NEW.end_utc AND end_utc > NEW.start_utc
    );
END;

-- Places: never past the session's limit, unless staff said so (`over`).
CREATE TRIGGER places_within_capacity_insert
BEFORE INSERT ON bookings
WHEN NEW.session_id IS NOT NULL AND NEW.status NOT IN ('cancelled', 'declined') AND NEW.over = 0
BEGIN
    SELECT RAISE(ABORT, 'session is full')
    WHERE (
        SELECT COUNT(*) FROM bookings
        WHERE session_id = NEW.session_id AND status NOT IN ('cancelled', 'declined')
    ) >= (SELECT capacity FROM group_sessions WHERE id = NEW.session_id);
END;

CREATE TRIGGER places_within_capacity_update
BEFORE UPDATE OF status, session_id ON bookings
WHEN NEW.session_id IS NOT NULL AND NEW.status NOT IN ('cancelled', 'declined') AND NEW.over = 0
     AND (OLD.status IN ('cancelled', 'declined') OR OLD.session_id IS NOT NEW.session_id)
BEGIN
    SELECT RAISE(ABORT, 'session is full')
    WHERE (
        SELECT COUNT(*) FROM bookings
        WHERE session_id = NEW.session_id AND id != NEW.id AND status NOT IN ('cancelled', 'declined')
    ) >= (SELECT capacity FROM group_sessions WHERE id = NEW.session_id);
END;
