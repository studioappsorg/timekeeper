# Installing BookingStudio

On a fresh Ubuntu or Debian server (a $5–6 a month VPS is plenty), with a domain or subdomain
(for example `book.yourbusiness.com`) whose A record points at the server:

```sh
curl -fsSL https://booking.getstudioapps.com | sudo bash
```

It asks for the address, then installs Docker, BookingStudio and Caddy (which gets and renews the
HTTPS certificate), adds a `bookingstudio` command, and sets up a daily backup. Open the address:
the first person to sign up becomes the owner.

Run it again any time to change the address or repair an install; your data is kept.

## The `bookingstudio` command

```
bookingstudio status            Is it running?
bookingstudio logs [app|caddy]  Follow the logs
bookingstudio update            Get the latest version
bookingstudio backup            Back up now (daily backups keep two weeks)
bookingstudio restore FILE      Put a backup back
bookingstudio restart           After editing .env
```

Inside the container, for when someone is locked out:

```
docker compose -f /opt/bookingstudio/compose.yml exec app bookingstudio reset-password --email you@example.com
docker compose -f /opt/bookingstudio/compose.yml exec app bookingstudio two-factor-off you@example.com
```

## Options

`--domain`, `--email` (for the certificate), `--dir` (default `/opt/bookingstudio`), `--image`,
`--yes` (no questions), `--dry-run` (write the files only).

This installer runs its own Caddy on ports 80 and 443. Moving every Studio app onto one shared
Caddy is planned as a separate change across all the apps.
