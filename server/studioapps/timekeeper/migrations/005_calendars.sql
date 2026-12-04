-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/005_calendars.sql
--
-- 005: calendars. Each person has a private feed address (their bookings, to subscribe to from
-- Google, Outlook or Apple Calendar), and can connect calendars whose events count as busy
-- (an ICS address, or a CalDAV calendar). Only the times of those events are kept, never what
-- they're about.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

ALTER TABLE users ADD COLUMN feed_token TEXT;
CREATE UNIQUE INDEX users_by_feed_token ON users (feed_token) WHERE feed_token IS NOT NULL;

CREATE TABLE calendar_sources (
    id             TEXT PRIMARY KEY,
    user_id        TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    kind           TEXT NOT NULL CHECK (kind IN ('ics', 'caldav')),
    url            TEXT NOT NULL,
    username       TEXT NOT NULL DEFAULT '',
    password_enc   TEXT NOT NULL DEFAULT '',   -- encrypted with the install's secret key
    active         INTEGER NOT NULL DEFAULT 1,
    last_synced_at TEXT,
    last_error     TEXT NOT NULL DEFAULT '',
    events         INTEGER NOT NULL DEFAULT 0, -- how many busy times the last refresh found
    created_at     TEXT NOT NULL
);
CREATE INDEX calendar_sources_by_user ON calendar_sources (user_id);

CREATE TABLE busy_times (
    source_id TEXT NOT NULL REFERENCES calendar_sources (id) ON DELETE CASCADE,
    start_utc TEXT NOT NULL,
    end_utc   TEXT NOT NULL
);
CREATE INDEX busy_times_by_source ON busy_times (source_id, start_utc);
