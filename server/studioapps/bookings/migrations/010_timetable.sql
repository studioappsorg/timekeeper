-- Bookings ·
-- server/studioapps/bookings/migrations/010_timetable.sql
--
-- 010: the timetable. Each row is a weekly pattern ("Vinyasa, Mondays 6:00 am, Alex, Main
-- studio") in the business's time zone, from a date and optionally until one. The worker makes
-- sessions from it, as far ahead as the group's booking window, one per row per date
-- (`occurs_on`). A session made from the timetable is a real row: cover, moving one week or
-- cancelling one week edits that row alone, and marks it `changed` so later timetable changes
-- leave it as it is. A date the worker couldn't make (the person or room was already booked)
-- is kept in `timetable_skips`, so it's shown once rather than tried every few seconds.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

CREATE TABLE timetable (
    id         TEXT PRIMARY KEY,
    type_id    TEXT NOT NULL REFERENCES booking_types (id) ON DELETE CASCADE,
    user_id    TEXT NOT NULL REFERENCES users (id),
    room_id    TEXT REFERENCES rooms (id) ON DELETE SET NULL,
    weekday    INTEGER NOT NULL CHECK (weekday BETWEEN 1 AND 7),  -- 1 Monday ... 7 Sunday
    start_min  INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    capacity   INTEGER CHECK (capacity BETWEEN 1 AND 1000),       -- NULL: the group's
    starts_on  TEXT NOT NULL,                                     -- YYYY-MM-DD
    ends_on    TEXT,                                              -- NULL: no end
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (ends_on IS NULL OR ends_on >= starts_on)
);
CREATE INDEX timetable_by_type ON timetable (type_id);

ALTER TABLE group_sessions ADD COLUMN timetable_id TEXT REFERENCES timetable (id) ON DELETE SET NULL;
ALTER TABLE group_sessions ADD COLUMN occurs_on TEXT;           -- the timetable date it was made for
ALTER TABLE group_sessions ADD COLUMN changed INTEGER NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX one_session_per_timetable_date ON group_sessions (timetable_id, occurs_on)
    WHERE timetable_id IS NOT NULL;

CREATE TABLE timetable_skips (
    timetable_id TEXT NOT NULL REFERENCES timetable (id) ON DELETE CASCADE,
    occurs_on    TEXT NOT NULL,
    reason       TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    PRIMARY KEY (timetable_id, occurs_on)
);
