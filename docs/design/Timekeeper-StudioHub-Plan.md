# Timekeeper — repository and StudioHub module plan

> **Note (12 Dec 2026):** Timekeeper was renamed **Bookings** in 0.17.0. This document is kept as it was written; see `Bookings-rename-and-group-bookings.md`.

Version 0.5 · 4 Dec 2026 (renamed Booking → Timekeeper; T0–T4 done: 0.11.0 released and in the catalog)

BookingStudio 1.0.0 was built on 25 Nov 2026, before the Dec renames, the shared Caddy
(studio-edge), the `studioapps.*` namespace package, GHCR under `studioappsorg`, and
studio-checks. This plan renames it Timekeeper and brings it into line with Ledger and Campaign so StudioHub can list,
install and run it. It changes how the app is packaged and signed in to. It doesn't change what
the app does.

## 1. Names

The app is named **Timekeeper**, a one-word name like Campaign, Ledger and Pages.

| | Value |
|---|---|
| Product name | **Timekeeper** (formerly BookingStudio) |
| Repository | `studioappsorg/timekeeper` |
| Image | `ghcr.io/studioappsorg/timekeeper` |
| Hub slug and path | `timekeeper` → `studio.<domain>/timekeeper`, hosted `<account>.getstudioapps.com/timekeeper` |
| Install address | `https://getstudioapps.com/timekeeper` |
| Python package | `studioapps.timekeeper` (distribution `studioapps-timekeeper`) |
| Command | `timekeeper` (no alias needed: nothing was ever installed as `bookingstudio`) |
| Env prefix | `TIMEKEEPER_` (e.g. `TIMEKEEPER_BASE_URL`, `TIMEKEEPER_DATA_DIR`) |

BookingStudio was never released under its old name, so nothing needs `old_images`.
The original design's installer subdomain (`booking.` on getstudioapps.com) goes on the retired
list.

## 2. Repository setup (iteration T0)

1. Create an empty repository `studioappsorg/timekeeper`: public, MIT, no README.
2. Import the 1.0.0 history from `BookingStudio-1.0.0.zip`, keeping its tags, but re-tag them
   because nothing has been released yet:
   - keep the tags as `bookingstudio-v0.2`…`bookingstudio-v1.0.0` for history;
   - set the version to `0.11.0` in `server/pyproject.toml`. Timekeeper's first release as a hub
     app is a 0.x like the others. 1.0 comes after real users, as it will for Ledger.
3. Add the files the zip left out: `.vscode/` (launch, tasks, settings, extensions),
   `.gitattributes` (LF everywhere, `*.sh text eol=lf`), `.gitignore`, `.dockerignore`.
   Remove any `.DS_Store`.
4. Copy `.github/workflows/ci.yml` and `release.yml` from Ledger, with
   `IMAGE: ghcr.io/${{ github.repository_owner }}/timekeeper` and no `OLD_IMAGE`. CI downloads
   studio-checks' `check.py` and runs `check.py repo . timekeeper`.
5. `LICENSE` (MIT, Gavin Melhuish) and `NOTICE` for the Cal.diy port, as before.

## 3. Code moves (iteration T1)

- `server/timekeeperstudio/` → `server/studioapps/timekeeper/`. Never add `studioapps/__init__.py`.
  Set `namespaces = true` in setuptools.
- Imports, `[project.scripts]`, the Dockerfile's `CMD`, tests, `scripts/dev.mjs` and
  `.vscode/launch.json` follow.
- Env vars `BOOKINGSTUDIO_*` → `TIMEKEEPER_*`. No fallback is needed, since nothing was ever deployed under the old names.
- Theme: check it against the current linen/navy tokens Campaign and Ledger use, including
  the dark-theme blue contrast fix.
- F5 in VS Code: `scripts/dev_setup.py` (finds Python 3.12+ and Node 22+ itself, as Ledger's
  does) → venv, build, server on 8120, browser opens. One press, no second terminal.

## 4. Behind StudioHub (iteration T2)

Same contract as Ledger's `hub.py`, switched on with `STUDIO_HUB=on`. Without it, Timekeeper runs
on its own exactly as now.

**Environment** (StudioHub sets all of these when it installs Timekeeper)

| Variable | Meaning |
|---|---|
| `STUDIO_HUB` | `on` behind StudioHub |
| `STUDIO_BASE_PATH` | `/timekeeper` |
| `STUDIO_GATEWAY_IPS` | `172.31.250.2` (the shared Caddy) |
| `STUDIO_HUB_URL` | `http://studiohub-app:8090` |
| `STUDIO_APP_CREDENTIAL` | This install's credential for the hub's API |

**Identity:** trust the `X-Studio-*` headers and `X-Forwarded-For` only from
`STUDIO_GATEWAY_IPS`. Timekeeper's own login, password reset, invitations and install
administration turn off. Timekeeper knows people by their hub id and adds them the first time they
arrive.

**Roles** (in the manifest): `owner` (Owner) and `user` (Team member), the app's own two roles, so
nothing needs mapping. Team members manage their own calendar and bookings; owners manage
everyone's, plus booking types, settings and integrations.

**Data**

- Each account: `TIMEKEEPER_DATA_DIR/<account>/timekeeper/timekeeper.db`. This is the existing
  one-file-per-account layout, moved under the hub's account folder.
- Install-wide: `TIMEKEEPER_DATA_DIR/_apps/timekeeper/` (account list, API keys, outbox state if
  shared).

**Endpoints:** `/_studio/manifest`, `/health`, `accounts/{a}/provision`, `deprovision`,
`users/{id}` (PUT and DELETE), `sessions/revoke`, `stats` (bookings this week, upcoming),
`local-users` (GET and DELETE, for moving existing logins to the hub). Each checks the hub's
EdDSA token against `STUDIO_HUB_URL`'s JWKS.

**Public pages:** the customer booking pages, manage links, `embed.js` and calendar feeds stay
reachable without hub sign-in. Timekeeper's manifest lists them as public paths (`/book/`,
`/manage/`, `/embed.js`, `/app.js`, `/styles.css`, `/api/v1/public/`, `/api/v1/feeds/`), and
StudioHub's gateway already skips sign-in for an app's `public_paths`, so the hub needs no change.
Websites embed booking pages with `embed.js` (a frame), so no CORS is needed.

**Hub bar:** StudioHub's bar on top, and it opens as a hub tab (iframe, same hostname).

## 5. Standalone installer (iteration T3)

`install/install.sh` moves onto studio-edge, like Ledger's: `studioapps edge ensure`, then
`studioapps site add timekeeper`, with the app on the `studioapps` network at
`/opt/studioapps/timekeeper`. `DEFAULT_IMAGE=ghcr.io/studioappsorg/timekeeper`. Daily backups and
the `timekeeper` command for update, backup and restore stay. Add `install/server-test.sh` as
Ledger has.

## 6. Other repositories

- **studio-checks** `addresses.json`: add `timekeeper` (name Timekeeper, repo `timekeeper`, image
  `timekeeper`, install `https://getstudioapps.com/timekeeper`, installer `install/install.sh`), and
  retire `booking\.getstudioapps\.com` and `bookingstudio` image/repo names.
- **studio_hub** `catalog/catalog.json`: add the entry after Timekeeper's first release, pinned
  by digest:
  `{"slug": "timekeeper", "name": "Timekeeper", "port": 8080, "env": {"TIMEKEEPER_BASE_URL": "{public_url}/{slug}"}, …}`.
- **getstudioapps.com**: the `.htaccess` redirect for `/timekeeper`, from
  `check.py htaccess`.
- **ClientStudio integration** (later): Timekeeper sends `POST /api/v1/events` for booked,
  moved and cancelled, so customers appear as contacts. The Campaign hand-off stays as built.

## 7. Iterations

| | Work | Done when |
|---|---|---|
| T0 | Repository, history, workflows, dotfiles | CI green on `main` |
| T1 | Namespace, renames, F5 | All existing tests pass, and F5 opens the app on a Mac |
| T2 | StudioHub mode | `test_hub.py` passes (signed calls, headers from the gateway only, provisioning, roles, public paths), and a live run passes behind a real hub and Caddy 2.10 |
| T3 | Installer on studio-edge | `server-test.sh` passes on a real Docker host |
| T4 | First release `v0.11.0`, studio-checks entry, catalog entry | `check.py live` green, and StudioHub installs Timekeeper from Account > Apps |

## Decided while building

- Roles are `owner` and `user`, as above.
- One install serves every account on a hosted hub; customers' pages are at
  `<account>.getstudioapps.com/timekeeper/book/<person>`.
- The organisation's booking page is `/book/` (with the slash), so the public path `/book/` never
  covers the team's `/bookings`.
- The earlier "Sign in with Studio" (OpenID Connect) is removed: StudioHub's gateway replaces it.
