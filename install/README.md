# Installing Timekeeper

On a fresh Ubuntu or Debian server (a $5–6 a month VPS is plenty), with a domain or subdomain
(for example `book.yourbusiness.com`) whose A record points at the server:

```sh
curl -fsSL https://getstudioapps.com/timekeeper | sudo bash
```

It asks for the address, then installs Docker and the server's shared Caddy (the `studioapps`
command, from [studio-edge](https://github.com/studioappsorg/studio-edge)), which holds ports 80
and 443 and gets and renews each Studio app's HTTPS certificate. Timekeeper runs behind it, so
other Studio apps can share the server. It also adds a `timekeeper` command and a daily backup.
Open the address: the first person to sign up becomes the owner.

Run it again any time to change the address or repair an install; your data is kept.

To run Timekeeper with the other Studio apps behind one sign-in, install
[StudioHub](https://getstudioapps.com/hub) instead and add Timekeeper from Account > Apps.

## The `timekeeper` command

```
timekeeper status                   Is it running? And what the shared Caddy serves
timekeeper logs [app|caddy|access]  Follow the app's log, the shared Caddy's, or the access log
timekeeper update                   Get the latest version (backs up first)
timekeeper backup                   Back up now (daily backups keep two weeks)
timekeeper restore FILE             Put a backup back
timekeeper restart                  After editing .env
timekeeper reset-password EMAIL     For someone who's locked out
timekeeper two-factor-off EMAIL     For someone who can't get their login code
timekeeper uninstall                Stop it and take its site off the shared Caddy (data kept)
```

The shared Caddy has its own command: `studioapps sites`, `studioapps edge status`.

## Options

`--domain`, `--email` (for the certificate), `--dir` (default `/opt/studioapps/timekeeper`),
`--image`, `--edge-script FILE` (the shared Caddy's script from a file), `--caddy-extra TEXT`
(extra lines for Timekeeper's site), `--yes` (no questions), `--skip-dns-check`, `--dry-run`
(write the files only).

## Testing the installer

`install/server-test.sh` runs the real installer against Docker and the shared Caddy on a
throwaway VM (it takes over ports 80 and 443): a fresh install, backup and restore, running it
again, sharing the server with another app, uninstalling, and something else holding port 443.

```sh
docker build -f server/Dockerfile -t timekeeper-test .
sudo install/server-test.sh --image timekeeper-test --i-understand
```
