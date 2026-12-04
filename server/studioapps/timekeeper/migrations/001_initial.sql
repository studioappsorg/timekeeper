-- Timekeeper ·
-- server/studioapps/timekeeper/migrations/001_initial.sql
--
-- 001: the people who sign in, their sessions, password resets, emailed login codes,
-- account settings, API keys and the audit log.
--
-- Copyright (c) 2026 Gavin Melhuish
-- MIT License; see LICENSE in the project root.
-- SPDX-License-Identifier: MIT

CREATE TABLE users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,        -- normalised to lower case
    name          TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,               -- scrypt$<n>$<r>$<p>$<salt>$<hash>, or '!studio'
    role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('owner', 'user')),
    slug          TEXT NOT NULL UNIQUE,        -- their public booking address: /book/<slug>
    time_zone     TEXT NOT NULL DEFAULT 'UTC', -- IANA name; their hours are in this zone
    two_factor    INTEGER NOT NULL DEFAULT 0,  -- emailed code after the password
    signs_in_with TEXT NOT NULL DEFAULT 'password' CHECK (signs_in_with IN ('password', 'studio')),
    active        INTEGER NOT NULL DEFAULT 1,  -- 0: can't sign in or be booked; bookings stay
    created_at    TEXT NOT NULL,
    last_login_at TEXT
);

-- The session cookie holds a random token; only its SHA-256 is stored here.
CREATE TABLE sessions (
    token_hash   TEXT PRIMARY KEY,
    user_id      TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    csrf_token   TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);
CREATE INDEX sessions_by_user ON sessions (user_id);
CREATE INDEX sessions_by_expiry ON sessions (expires_at);

-- "Forgot your password?" links: only a hash of each token; one use, one hour.
CREATE TABLE password_resets (
    token_hash  TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    used_at     TEXT
);
CREATE INDEX password_resets_by_user ON password_resets (user_id);

-- Two-factor login: a 6-digit code emailed after the password.
CREATE TABLE login_challenges (
    id_hash    TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    purpose    TEXT NOT NULL,                 -- 'login' or 'enable'
    code_hash  TEXT NOT NULL,
    attempts   INTEGER NOT NULL DEFAULT 0,
    sends      INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    sent_at    TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

-- "Don't ask again on this device" for 30 days.
CREATE TABLE trusted_devices (
    token_hash   TEXT PRIMARY KEY,
    user_id      TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    last_used_at TEXT NOT NULL
);

-- Account settings, one JSON value per key (organisation, smtp, templates, integrations ...).
CREATE TABLE settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Who changed what. Kept for 12 months (trimmed by the worker).
CREATE TABLE audit_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    at      TEXT NOT NULL,
    actor   TEXT NOT NULL,                    -- a user id, 'customer', 'api:<key id>' or 'system'
    action  TEXT NOT NULL,                    -- e.g. 'booking.cancelled'
    target  TEXT,                             -- the id it was done to
    detail  TEXT NOT NULL DEFAULT '{}'        -- JSON
);
CREATE INDEX audit_by_time ON audit_log (at);
CREATE INDEX audit_by_target ON audit_log (target);

-- Integration keys (Authorization: Bearer tkk_...). Only the SHA-256 is kept.
CREATE TABLE api_keys (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    prefix       TEXT NOT NULL,               -- the first characters, to recognise it by
    key_hash     TEXT NOT NULL UNIQUE,
    created_by   TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at   TEXT
);
