-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/006_webhooks.sql
--
-- 006: webhooks. Each is an address that's sent a signed JSON message when bookings change.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

CREATE TABLE webhooks (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    url         TEXT NOT NULL,
    secret      TEXT NOT NULL,                 -- signs each message (HMAC-SHA256)
    events      TEXT NOT NULL DEFAULT '[]',    -- JSON list; empty means every event
    active      INTEGER NOT NULL DEFAULT 1,
    last_status TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
