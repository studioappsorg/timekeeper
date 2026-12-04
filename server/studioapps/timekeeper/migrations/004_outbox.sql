-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/004_outbox.sql
--
-- 004: the outbox. Emails, reminders, webhooks and integration calls are written here in the
-- same transaction as the booking change that causes them, and the background worker sends
-- them afterwards, trying again with growing gaps if a server is down.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

CREATE TABLE outbox (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,                -- 'notify', 'reminder', 'webhook', 'campaign'
    booking_id  TEXT,
    payload     TEXT NOT NULL DEFAULT '{}',   -- JSON
    run_at      TEXT NOT NULL,                -- UTC; not before this
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'failed', 'dropped')),
    attempts    INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX outbox_due ON outbox (status, run_at);
CREATE INDEX outbox_by_booking ON outbox (booking_id);
