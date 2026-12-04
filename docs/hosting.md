# Hosting Timekeeper for many accounts

One install can serve many organisations ("accounts"), each at
`https://<account>.getstudioapps.com/timekeeper`. Each account's data is its own SQLite file in its
own folder, `/data/<account>/timekeeper/timekeeper.db`, so accounts can never see each other's data and
one busy account never holds up another.

## Settings

| Variable | |
|---|---|
| `TIMEKEEPER_HOSTED=1` | Turn hosted mode on |
| `TIMEKEEPER_HOSTED_DOMAIN` | Default `getstudioapps.com`; the account is the part before it |
| `TIMEKEEPER_BASE_PATH` | Default `/timekeeper` when hosted |
| `TIMEKEEPER_STUDIO_ISSUER`, `_CLIENT_ID`, `_CLIENT_SECRET`, `_HUB_URL` | Sign in with Studio for every account |
| `TIMEKEEPER_STUDIO_OWNER_GROUP`, `_USER_GROUP` | Group names (default `timekeeper-owners`, `timekeeper-users`) |

The front proxy sends `*.getstudioapps.com/timekeeper/*` to Timekeeper unchanged (no path
stripping); Timekeeper sends any other path on the address to `/timekeeper/`.

## Accounts

Visitors can't create accounts. Make them with StudioHub, or on the server:

```
timekeeper account create acme --owner-email owner@acme.com --title "Acme Clinic"
timekeeper account list
timekeeper account delete acme --confirm acme
```

Hosted installs have no first-run setup screen. Webhooks, calendars and Campaign addresses must
be on the public internet (private network addresses are refused).

## Still to decide

Usage limits per account, and SCIM provisioning from StudioHub (today, people are added the first
time they sign in, from their groups).
