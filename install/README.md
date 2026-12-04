# Installing Timekeeper

On a fresh Ubuntu or Debian server (a $5–6 a month VPS is plenty), with a domain or subdomain
(for example `book.yourbusiness.com`) whose A record points at the server:

```sh
curl -fsSL https://getstudioapps.com/timekeeper | sudo bash
```

It asks for the address, then installs Docker, Timekeeper and Caddy (which gets and renews the
HTTPS certificate), adds a `timekeeper` command, and sets up a daily backup. Open the address:
the first person to sign up becomes the owner.

Run it again any time to change the address or repair an install; your data is kept.

## The `timekeeper` command

```
timekeeper status            Is it running?
timekeeper logs [app|caddy]  Follow the logs
timekeeper update            Get the latest version
timekeeper backup            Back up now (daily backups keep two weeks)
timekeeper restore FILE      Put a backup back
timekeeper restart           After editing .env
```

Inside the container, for when someone is locked out:

```
docker compose -f /opt/timekeeper/compose.yml exec app timekeeper reset-password --email you@example.com
docker compose -f /opt/timekeeper/compose.yml exec app timekeeper two-factor-off you@example.com
```

## Options

`--domain`, `--email` (for the certificate), `--dir` (default `/opt/timekeeper`), `--image`,
`--yes` (no questions), `--dry-run` (write the files only).

This installer runs its own Caddy on ports 80 and 443. Moving every Studio app onto one shared
Caddy is planned as a separate change across all the apps.
