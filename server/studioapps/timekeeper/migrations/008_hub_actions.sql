-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/008_hub_actions.sql
--
-- 008: StudioHub's automations calling Timekeeper (contract 2). A call that worked is kept for
-- 7 days under its Idempotency-Key, saved with the booking it made, so the hub's retries never
-- book twice.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

CREATE TABLE hub_actions (
    key         TEXT PRIMARY KEY,
    action      TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    reply       TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX hub_actions_by_age ON hub_actions (created_at);
