-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/007_hub.sql
--
-- 007: behind StudioHub. Each person signed in by the hub is known by the hub's id for them, so
-- a change of email in the hub follows them here. People who log in with a Timekeeper password
-- have none.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

ALTER TABLE users ADD COLUMN hub_user_id TEXT;
CREATE UNIQUE INDEX users_by_hub_id ON users (hub_user_id) WHERE hub_user_id IS NOT NULL;
