# Hosting Bookings for many accounts

Hosted Studio Apps run Bookings behind a hosted StudioHub (see "Behind StudioHub" in the README):
the hub gives `BOOKINGS_BASE_URL=https://{account}.getstudioapps.com/bookings` and names the
account on every request. What follows is Bookings' own hosted mode, for many accounts without
StudioHub.

One install can serve many organisations ("accounts"), each at
`https://<account>.getstudioapps.com/bookings`. Each account's data is its own SQLite file in its
own folder, `/data/<account>/bookings/bookings.db`, so accounts can never see each other's data and
one busy account never holds up another.

## Settings

| Variable | |
|---|---|
| `BOOKINGS_HOSTED=1` | Turn hosted mode on |
| `BOOKINGS_HOSTED_DOMAIN` | Default `getstudioapps.com`; the account is the part before it |
| `BOOKINGS_BASE_PATH` | Default `/bookings` when hosted |

The front proxy sends `*.getstudioapps.com/bookings/*` to Bookings unchanged (no path
stripping); Bookings sends any other path on the address to `/bookings/`.

## Accounts

Visitors can't create accounts. Make them with StudioHub, or on the server:

```
bookings account create acme --owner-email owner@acme.com --title "Acme Clinic"
bookings account list
bookings account delete acme --confirm acme
```

Hosted installs have no first-run setup screen. Webhooks, calendars and Campaign addresses must
be on the public internet (private network addresses are refused).

## Still to decide

Usage limits per account.
