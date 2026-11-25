# Hosting BookingStudio for many accounts

One install can serve many organisations ("accounts"), each at
`https://<account>.getstudioapps.com/booking`. Each account's data is its own SQLite file in its
own folder, `/data/<account>/booking/booking.db`, so accounts can never see each other's data and
one busy account never holds up another.

## Settings

| Variable | |
|---|---|
| `BOOKINGSTUDIO_HOSTED=1` | Turn hosted mode on |
| `BOOKINGSTUDIO_HOSTED_DOMAIN` | Default `getstudioapps.com`; the account is the part before it |
| `BOOKINGSTUDIO_BASE_PATH` | Default `/booking` when hosted |
| `BOOKINGSTUDIO_STUDIO_ISSUER`, `_CLIENT_ID`, `_CLIENT_SECRET`, `_HUB_URL` | Sign in with Studio for every account |
| `BOOKINGSTUDIO_STUDIO_OWNER_GROUP`, `_USER_GROUP` | Group names (default `bookingstudio-owners`, `bookingstudio-users`) |

The front proxy sends `*.getstudioapps.com/booking/*` to BookingStudio unchanged (no path
stripping); BookingStudio sends any other path on the address to `/booking/`.

## Accounts

Visitors can't create accounts. Make them with StudioHub, or on the server:

```
bookingstudio account create acme --owner-email owner@acme.com --title "Acme Clinic"
bookingstudio account list
bookingstudio account delete acme --confirm acme
```

Hosted installs have no first-run setup screen. Webhooks, calendars and MailStudio addresses must
be on the public internet (private network addresses are refused).

## Still to decide

Usage limits per account, and SCIM provisioning from StudioHub (today, people are added the first
time they sign in, from their groups).
