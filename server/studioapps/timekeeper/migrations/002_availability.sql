-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/002_availability.sql
--
-- 002: when each person works. Named weekly schedules (one is their default), date overrides
-- (different hours, or not working, on a date) and blocked periods (leave, holidays, one-off
-- blocks). Hours are wall-clock minutes in the person's own time zone; blocked periods are UTC.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

CREATE TABLE schedules (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX schedules_by_user ON schedules (user_id);
CREATE UNIQUE INDEX one_default_schedule ON schedules (user_id) WHERE is_default = 1;

CREATE TABLE schedule_hours (
    schedule_id TEXT NOT NULL REFERENCES schedules (id) ON DELETE CASCADE,
    weekday     INTEGER NOT NULL CHECK (weekday BETWEEN 1 AND 7),   -- 1 Monday ... 7 Sunday
    start_min   INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min     INTEGER NOT NULL CHECK (end_min BETWEEN 1 AND 1440),
    CHECK (end_min > start_min)
);
CREATE INDEX schedule_hours_by_schedule ON schedule_hours (schedule_id);

-- A date with different hours. A row with no times means not working that day.
CREATE TABLE date_overrides (
    id        TEXT PRIMARY KEY,
    user_id   TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    day       TEXT NOT NULL,                  -- YYYY-MM-DD in the person's time zone
    start_min INTEGER,
    end_min   INTEGER,
    note      TEXT NOT NULL DEFAULT '',
    CHECK ((start_min IS NULL AND end_min IS NULL) OR (end_min > start_min))
);
CREATE INDEX overrides_by_user_day ON date_overrides (user_id, day);

CREATE TABLE blocks (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    start_utc  TEXT NOT NULL,
    end_utc    TEXT NOT NULL,
    kind       TEXT NOT NULL DEFAULT 'block' CHECK (kind IN ('block', 'leave', 'holiday')),
    all_day    INTEGER NOT NULL DEFAULT 0,
    reason     TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK (end_utc > start_utc)
);
CREATE INDEX blocks_by_user_time ON blocks (user_id, start_utc);
