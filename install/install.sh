#!/usr/bin/env bash
# Bookings installer: https://github.com/studioappsorg/bookings
#
#   curl -fsSL https://getstudioapps.com/bookings | sudo bash
#
# On a fresh Ubuntu or Debian server, this:
#   1. installs Docker (if it isn't there),
#   2. checks your domain points at this server,
#   3. sets up the server's shared Caddy (the `studioapps` command, from studio-edge),
#      which every Studio app on the server uses. It holds ports 80 and 443 and gets and
#      renews each app's HTTPS certificate, so other Studio apps can share the server,
#   4. runs Bookings behind it, and adds a `bookings` command for updates, backups and
#      logs, and a daily backup.
#
# Running it again is safe: it keeps your data and settings and updates the setup.
#
# Options (all optional; you're asked for anything missing):
#   --domain book.example.com   the address Bookings will live at
#   --email you@example.com     for certificate expiry notices from Let's Encrypt
#   --dir DIR                   where it's installed (default /opt/studioapps/bookings)
#   --image IMAGE               the Bookings container image to run
#   --edge-script FILE          install the shared Caddy's script from this file, not GitHub
#   --caddy-extra TEXT          extra lines for Bookings' site in Caddy, e.g. "tls internal"
#   --yes                       don't ask questions (needs --domain)
#   --skip-dns-check            don't check the domain points here
#   --dry-run                   write the files, but don't install or start anything
#
# Copyright (c) 2026 Gavin Melhuish
# MIT License; see LICENSE in the project root.
# SPDX-License-Identifier: MIT

# Plain `sh` (dash on Ubuntu) can't run this script. Say so before it trips over Bash syntax.
if [ -z "${BASH_VERSION:-}" ]; then
  echo "Bookings' installer needs bash. Run it like this:" >&2
  echo "  curl -fsSL https://getstudioapps.com/bookings | sudo bash" >&2
  exit 1
fi

set -Eeuo pipefail
# Never stop silently: say where it went wrong.
trap 'printf "\nError: the installer stopped unexpectedly (line %s). Please report this, with the output above.\n" "$LINENO" >&2' ERR

# Until 1.0 the newest release; from 1.0, the major version (`:1`), so a future 2.0
# with breaking changes never arrives through `bookings update` by surprise.
DEFAULT_IMAGE="ghcr.io/studioappsorg/bookings:latest"
DEFAULT_DIR="/opt/studioapps/bookings"
APP_UID=10001  # the container's bookings user

# The shared Caddy's script (studio-edge), pinned to the version this installer was tested
# with. To move to a newer one, run install/server-test.sh with it, then change both values.
EDGE_VERSION="0.1.0"
EDGE_SHA256="e52391e30d05f40ff1c0c42074e36c4658f9892d0be76277d058d7a6cb066bef"
EDGE_URL="https://github.com/studioappsorg/studio-edge/releases/download/v$EDGE_VERSION/edge-$EDGE_VERSION.sh"
# Fixed by studio-edge: the shared Caddy is always at 172.31.250.2 on the studioapps network.
EDGE_DIR="${STUDIOAPPS_EDGE_DIR:-/opt/studioapps/edge}"
SITE_NAME="bookings"
APP_HOST="bookings-app"

# Everything runs from main(), at the very end, so a half-downloaded script does nothing.

bold=""; dim=""; red=""; green=""; reset=""
if [ -t 1 ]; then
  bold=$'\e[1m'; dim=$'\e[2m'; red=$'\e[31m'; green=$'\e[32m'; reset=$'\e[0m'
fi

say()  { printf '%s\n' "$*"; }
step() { printf '\n%s==> %s%s\n' "$bold" "$*" "$reset"; }
ok()   { printf '%s✓%s %s\n' "$green" "$reset" "$*"; }
warn() { printf '%s!%s %s\n' "$red" "$reset" "$*" >&2; }
die()  { printf '\n%sError:%s %s\n' "$red" "$reset" "$*" >&2; exit 1; }

# Questions read from the terminal, because stdin is this script when piped from curl.
has_tty() { [ -r /dev/tty ] && [ -w /dev/tty ] && { : < /dev/tty; } 2>/dev/null; }
ask() {
  local prompt=$1 default=${2:-} answer
  if [ -n "$default" ]; then prompt="$prompt [$default]"; fi
  printf '%s: ' "$prompt" > /dev/tty
  IFS= read -r answer < /dev/tty || answer=""
  printf '%s' "${answer:-$default}"
}

valid_domain() {
  [[ $1 =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]]
}

usage() { sed -n '2,26p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//'; }

# ---------------------------------------------------------------------------

parse_args() {
  DOMAIN=""; ACME_EMAIL=""; DIR="$DEFAULT_DIR"; IMAGE=""; YES=0; DRY_RUN=0; SKIP_DNS=0
  EDGE_SCRIPT=""; CADDY_EXTRA=""
  while [ $# -gt 0 ]; do
    case $1 in
      --domain) DOMAIN=${2:-}; shift 2 ;;
      --email) ACME_EMAIL=${2:-}; shift 2 ;;
      --dir) DIR=${2:-}; shift 2 ;;
      --image) IMAGE=${2:-}; shift 2 ;;
      --edge-script) EDGE_SCRIPT=${2:-}; shift 2 ;;
      --caddy-extra) CADDY_EXTRA=${2:-}; shift 2 ;;
      --yes|-y) YES=1; shift ;;
      --skip-dns-check) SKIP_DNS=1; shift ;;
      --dry-run) DRY_RUN=1; shift ;;
      --help|-h) usage; exit 0 ;;
      *) die "Unknown option: $1 (try --help)" ;;
    esac
  done
  DOMAIN=$(printf '%s' "$DOMAIN" | tr '[:upper:]' '[:lower:]' | sed 's|^https\{0,1\}://||; s|/.*$||')
  DIR=${DIR%/}
  [ -n "$DIR" ] && [ "$DIR" != "/" ] || die "--dir needs a folder, e.g. --dir /opt/studioapps/bookings"
  if [ -n "$EDGE_SCRIPT" ] && [ ! -f "$EDGE_SCRIPT" ]; then die "No such file: $EDGE_SCRIPT"; fi
}

# Timekeeper was renamed Bookings in 0.17.0. An install in the old folder is moved here, data and
# all, the first time the installer runs; the app then moves its database folder (config.py).
OLD_DIR="/opt/studioapps/timekeeper"
OLD_SITE="timekeeper"

move_old_install() {
  [ "$DIR" = "$DEFAULT_DIR" ] && [ ! -e "$DIR" ] && [ -f "$OLD_DIR/compose.yml" ] || return 0
  step "Moving Timekeeper (now called Bookings) from $OLD_DIR to $DIR"
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would stop it and move the folder)${reset}"; return; fi
  [ "$(id -u)" -eq 0 ] || die "Run the installer as root (with sudo)."
  (cd "$OLD_DIR" && docker compose --project-directory "$OLD_DIR" down) || die "Couldn't stop Timekeeper in $OLD_DIR."
  if command -v studioapps >/dev/null 2>&1; then studioapps site remove "$OLD_SITE" || true; fi
  rm -f /usr/local/bin/timekeeper /etc/cron.daily/timekeeper-backup "$OLD_DIR/$OLD_SITE.caddy"
  mkdir -p "$(dirname "$DIR")"
  mv "$OLD_DIR" "$DIR"
  ok "Moved; its data and backups came with it"
}

load_existing() {
  # Re-running: keep what was chosen last time unless told otherwise.
  if [ -f "$DIR/.env" ]; then
    local key value
    while IFS='=' read -r key value; do
      case $key in
        BOOKINGS_DOMAIN|TIMEKEEPER_DOMAIN) [ -n "$DOMAIN" ] || DOMAIN=$value ;;
        ACME_EMAIL) [ -n "$ACME_EMAIL" ] || ACME_EMAIL=$value ;;
        BOOKINGS_IMAGE) [ -n "$IMAGE" ] || IMAGE=$value ;;
        # A Timekeeper install's image is the old name: Bookings' image replaces it.
        TIMEKEEPER_IMAGE) ;;
      esac
    done < "$DIR/.env"
    EXISTING=1
  else
    EXISTING=0
  fi
  [ -n "$IMAGE" ] || IMAGE=$DEFAULT_IMAGE
}

check_system() {
  step "Checking this server"
  [ "$(uname -s)" = "Linux" ] || die "Bookings installs on Linux servers."
  if [ "$DRY_RUN" -eq 0 ] && [ "$(id -u)" -ne 0 ]; then
    die "Run it as root: curl -fsSL https://getstudioapps.com/bookings | sudo bash"
  fi
  case $(uname -m) in
    x86_64|amd64|aarch64|arm64) ;;
    *) die "This processor ($(uname -m)) isn't supported. Use a 64-bit Intel/AMD or ARM server." ;;
  esac
  local memory_mb disk_mb
  memory_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 0)
  if [ "$memory_mb" -gt 0 ] && [ "$memory_mb" -lt 900 ]; then
    warn "This server has ${memory_mb} MB of memory. 1 GB or more is recommended."
  fi
  local probe=$DIR  # the nearest folder that exists: on some servers even /opt doesn't yet
  while [ ! -d "$probe" ]; do probe=$(dirname "$probe"); done
  disk_mb=$(df -Pm "$probe" 2>/dev/null | awk 'NR==2 {print $4}' || true)
  if [ -n "$disk_mb" ] && [ "$disk_mb" -lt 2048 ]; then
    warn "Only ${disk_mb} MB of disk space is free. 2 GB or more is recommended."
  fi
  # shellcheck disable=SC1091
  ok "$(. /etc/os-release 2>/dev/null && printf '%s' "${PRETTY_NAME:-Linux}"), $(uname -m), ${memory_mb} MB memory"
}

# Catch servers that can't reach the internet, or have no public IPv4 address, before
# anything else: otherwise they fail later with confusing download or certificate errors.
check_internet() {
  local problem=""
  if command -v ip >/dev/null 2>&1 && ! ip -4 route show default 2>/dev/null | grep -q .; then
    problem="This server has no public IPv4 address (it has no IPv4 route to the internet).
Bookings needs one: your domain's A record points to it, and it's how the server downloads
Docker and Bookings. In your hosting provider's dashboard, make sure the server has a public
IPv4 address (some providers offer IPv6-only or private-network-only servers). Then restart the
server and run the installer again."
  elif command -v curl >/dev/null 2>&1 && ! curl -4 -fsS --max-time 15 -o /dev/null https://get.docker.com 2>/dev/null; then
    problem="This server can't reach the internet: https://get.docker.com didn't answer.
Check its network and firewall settings in your hosting provider's dashboard (outgoing
connections must be allowed), then run the installer again."
  fi
  [ -z "$problem" ] && return
  # For install/server-test.sh, on a machine whose network allows only what the test needs.
  if [ "${BOOKINGS_SKIP_INTERNET_CHECK:-0}" = 1 ]; then warn "(not checked) $problem"; return; fi
  if [ "$DRY_RUN" -eq 1 ]; then warn "(dry run) $problem"; return; fi
  die "$problem"
}

choose_domain() {
  step "Your Bookings address"
  if [ -z "$DOMAIN" ]; then
    if [ "$YES" -eq 1 ] || ! has_tty; then die "Give the address with --domain, e.g. --domain book.yourbusiness.com"; fi
    say "Bookings needs its own address, like ${bold}book.yourbusiness.com${reset}."
    say "In your domain's DNS settings, add an ${bold}A record${reset} for it pointing to this server's IP address."
    while :; do
      DOMAIN=$(ask "Address" | tr '[:upper:]' '[:lower:]' | sed 's|^https\{0,1\}://||; s|/.*$||')
      valid_domain "$DOMAIN" && break
      warn "That doesn't look like a domain name. Try something like book.yourbusiness.com"
    done
  fi
  valid_domain "$DOMAIN" || die "\"$DOMAIN\" isn't a valid domain name."
  if [ -z "$ACME_EMAIL" ] && [ "$YES" -eq 0 ] && has_tty; then
    ACME_EMAIL=$(ask "Your email, for certificate notices (optional)" "")
  fi
  ok "https://$DOMAIN"
}

install_docker() {
  step "Docker"
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    local version
    version=$(docker version --format '{{.Server.Version}}' 2>/dev/null) || version=""
    if [ -z "$version" ] && [ "$DRY_RUN" -eq 0 ]; then
      systemctl start docker >/dev/null 2>&1 || true
      version=$(docker version --format '{{.Server.Version}}' 2>/dev/null) || version=""
      [ -n "$version" ] || die "Docker is installed but isn't running. Try: systemctl start docker"
    fi
    ok "Docker ${version:+$version }is ready"
    return
  fi
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would install Docker from get.docker.com)${reset}"; return; fi
  command -v curl >/dev/null 2>&1 || { apt-get update -qq && apt-get install -y -qq curl; }
  say "Installing Docker (a minute or two)..."
  curl -fsSL https://get.docker.com | sh >/tmp/bookings-docker-install.log 2>&1 \
    || die "Installing Docker failed. Details: /tmp/bookings-docker-install.log"
  systemctl enable --now docker >/dev/null 2>&1 || true
  docker compose version >/dev/null 2>&1 || die "Docker installed, but 'docker compose' isn't available."
  ok "Docker installed"
}

public_ip() {
  curl -4 -fsS --max-time 10 https://api.ipify.org 2>/dev/null \
    || curl -4 -fsS --max-time 10 https://ifconfig.me 2>/dev/null \
    || true
}

resolved_ips() {
  getent ahostsv4 "$DOMAIN" 2>/dev/null | awk '{print $1}' | sort -u
}

check_dns() {
  step "Checking $DOMAIN points to this server"
  if [ "$SKIP_DNS" -eq 1 ] || [ "$DRY_RUN" -eq 1 ]; then say "${dim}(skipped)${reset}"; return; fi
  local ip found
  ip=$(public_ip)
  [ -n "$ip" ] || { warn "Couldn't find this server's public IP address; skipping the check."; return; }
  while :; do
    found=$(resolved_ips | tr '\n' ' ')
    if printf ' %s ' "$found" | grep -q " $ip "; then ok "$DOMAIN → $ip"; return; fi
    warn "$DOMAIN points to: ${found:-nothing yet}. It needs to point to this server: $ip"
    say "Add (or fix) an A record for $DOMAIN with the value ${bold}$ip${reset} at your domain's DNS provider."
    say "Changes usually show up within a few minutes, sometimes longer."
    if [ "$YES" -eq 1 ] || ! has_tty; then die "The domain doesn't point here yet. Run the installer again once it does."; fi
    ask "Press Enter to check again (or Ctrl+C to stop)" "" >/dev/null
  done
}

# ---------------------------------------------------------------------------
# The shared Caddy (studio-edge)

version_at_least() { printf '%s\n%s\n' "$2" "$1" | sort -V -C; }

install_edge() {
  step "The shared Caddy"
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would install studioapps $EDGE_VERSION and start the shared Caddy)${reset}"; return; fi
  local have=""
  if command -v studioapps >/dev/null 2>&1; then have=$(studioapps version 2>/dev/null || true); fi
  if [ -n "$have" ] && [ -z "$EDGE_SCRIPT" ] && version_at_least "$have" "$EDGE_VERSION"; then
    ok "The studioapps command is already here ($have)"
    return
  fi
  local tmp sum
  tmp=$(mktemp)
  if [ -n "$EDGE_SCRIPT" ]; then
    cp "$EDGE_SCRIPT" "$tmp"
    sum=$(sha256sum "$tmp" | cut -d' ' -f1)
    [ "$sum" = "$EDGE_SHA256" ] || warn "$EDGE_SCRIPT isn't the tested studio-edge $EDGE_VERSION (SHA-256 $sum). Using it anyway, as asked."
  else
    if ! curl -fsSL --max-time 60 "$EDGE_URL" -o "$tmp"; then
      rm -f "${tmp:?}"
      die "Couldn't download the shared Caddy's script from $EDGE_URL"
    fi
    sum=$(sha256sum "$tmp" | cut -d' ' -f1)
    if [ "$sum" != "$EDGE_SHA256" ]; then
      rm -f "${tmp:?}"
      die "The shared Caddy's script from $EDGE_URL isn't the one this installer was tested with (SHA-256 $sum, expected $EDGE_SHA256). Nothing was changed."
    fi
  fi
  install -m 0755 "$tmp" /usr/local/bin/studioapps
  rm -f "${tmp:?}"
  ok "Installed the studioapps command ($(studioapps version))"
}

ensure_edge() {
  [ "$DRY_RUN" -eq 1 ] && return 0
  if [ -n "$ACME_EMAIL" ]; then
    studioapps edge ensure --email "$ACME_EMAIL"
  else
    studioapps edge ensure
  fi
}

# ---------------------------------------------------------------------------
# Files

write_env() {
  cat > "$DIR/.env" <<EOF
# Bookings settings, read by docker compose. Edit, then run: bookings restart
BOOKINGS_DOMAIN=$DOMAIN
ACME_EMAIL=$ACME_EMAIL
BOOKINGS_IMAGE=$IMAGE
EOF
  chmod 600 "$DIR/.env"
}

write_compose() {
  cat > "$DIR/compose.yml" <<'EOF'
# Written by the Bookings installer; re-running it replaces this file.
# Your settings are in .env; your data is in ./data.
name: bookings

services:
  app:
    image: ${BOOKINGS_IMAGE}
    restart: unless-stopped
    environment:
      BOOKINGS_BASE_URL: https://${BOOKINGS_DOMAIN}
      # Requests come only through the server's shared Caddy, which is always at 172.31.250.2.
      # Forwarded client addresses (used to slow down password guessing and floods of
      # bookings) are trusted from it only.
      BOOKINGS_TRUSTED_PROXIES: "172.31.250.2"
    volumes:
      - ./data:/data
    networks:
      default: {}
      studioapps:
        aliases: [bookings-app]
    logging:
      driver: local
      options:
        max-size: 10m

networks:
  # The shared Caddy's network, made by `studioapps edge ensure`.
  studioapps:
    external: true
EOF
}

# Bookings' site in the shared Caddy. The `studio` snippet adds compression, HSTS and
# an access log (bookings logs access).
write_site() {
  {
    printf '# Written by the Bookings installer (%s). Re-running it replaces this file.\n' "$DIR"
    printf '%s {\n' "$DOMAIN"
    printf '\timport studio %s\n' "$SITE_NAME"
    printf '\trequest_body {\n\t\tmax_size 5MB\n\t}\n'
    if [ -n "$CADDY_EXTRA" ]; then printf '%s\n' "$CADDY_EXTRA" | sed 's/^/\t/'; fi
    printf '\treverse_proxy %s:8080\n' "$APP_HOST"
    printf '}\n'
  } > "$DIR/$SITE_NAME.caddy"
}

add_site() {
  step "Adding https://$DOMAIN to the shared Caddy"
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would run studioapps site add $SITE_NAME)${reset}"; return; fi
  if ! studioapps site add "$SITE_NAME" --file "$DIR/$SITE_NAME.caddy"; then
    die "The shared Caddy refused Bookings' site (see above), so nothing changed there. Fix $DIR/$SITE_NAME.caddy and run the installer again."
  fi
}

write_files() {
  step "Writing the setup to $DIR"
  mkdir -p "$DIR/data" "$DIR/backups"
  write_env
  write_compose
  write_site
  if [ "$DRY_RUN" -eq 0 ]; then chown -R "$APP_UID:$APP_UID" "$DIR/data"; fi
  chmod 700 "$DIR/backups"
  ok "compose.yml, $SITE_NAME.caddy and .env"
}

install_command() {
  local bin=/usr/local/bin/bookings cron=/etc/cron.daily/bookings-backup
  if [ "$DRY_RUN" -eq 1 ]; then bin="$DIR/bookings"; cron="$DIR/bookings-backup.cron"; fi
  write_ctl > "$bin"
  chmod 755 "$bin"
  printf '#!/bin/sh\n# Daily Bookings backup, keeping two weeks.\n%s backup --keep 14 --quiet\n' "$bin" > "$cron"
  chmod 755 "$cron"
  ok "Added the 'bookings' command and a daily backup"
}

# The `bookings` command installed on the server.
write_ctl() {
  printf '#!/usr/bin/env bash\nBOOKINGS_DIR=%q\nEDGE_DIR=%q\nSITE_NAME=%q\n' "$DIR" "$EDGE_DIR" "$SITE_NAME"
  cat <<'EOF'
# Manage Bookings. Installed by the Bookings installer.
set -euo pipefail
cd "$BOOKINGS_DIR"
compose() { docker compose --project-directory "$BOOKINGS_DIR" "$@"; }
domain() { sed -n 's/^BOOKINGS_DOMAIN=//p' .env; }

usage() {
  cat <<USAGE
Usage: bookings COMMAND

  status                     Is it running? Shows the address, and what the shared Caddy serves.
  logs [app|caddy|access]    Follow the app's log, the shared Caddy's, or Bookings'
                             access log (Ctrl+C to stop).
  update                     Get the latest version and restart. Your data is backed up first.
  backup [--keep N]          Back up the database and secret key to $BOOKINGS_DIR/backups.
  restore FILE               Replace everything with a backup (asks first).
  restart | stop | start
  reset-password EMAIL       Set a new password for someone who's locked out.
  two-factor-off EMAIL       Turn off two-factor login for someone who can't get their code.
  uninstall                  Stop Bookings and take its site off the shared Caddy.
                             The data and backups are kept in $BOOKINGS_DIR.
  version

The shared Caddy, which other Studio apps on this server also use, has its own command:
studioapps (try: studioapps sites).
USAGE
}

backup() {
  local keep=0 quiet=0 stamp file
  while [ $# -gt 0 ]; do
    case $1 in --keep) keep=$2; shift 2 ;; --quiet) quiet=1; shift ;; *) shift ;; esac
  done
  stamp=$(date +%Y-%m-%d-%H%M%S)
  compose exec -T app bookings backup "/data/backups/snapshot-$stamp.db" >/dev/null
  file="backups/bookings-$stamp.tar.gz"
  local parts=("backups/snapshot-$stamp.db")
  # The secret key decrypts stored passwords (email, calendars) and keys: it goes with the database.
  if [ -f data/secret.key ]; then parts+=(secret.key); fi
  tar -czf "$file" -C data "${parts[@]}"
  rm -f "data/backups/snapshot-$stamp.db"
  chmod 600 "$file"
  if [ "$keep" -gt 0 ]; then
    find backups -maxdepth 1 -name 'bookings-*.tar.gz' | sort -r | tail -n +"$((keep + 1))" | xargs -r rm -f
  fi
  [ "$quiet" -eq 1 ] || echo "Backed up to $BOOKINGS_DIR/$file"
}

uninstall() {
  local answer
  printf 'This stops Bookings and takes https://%s off the shared Caddy.\n' "$(domain)"
  printf 'Your data and backups stay in %s. Type "uninstall" to continue: ' "$BOOKINGS_DIR"
  read -r answer
  [ "$answer" = "uninstall" ] || { echo "Cancelled."; exit 1; }
  backup || true
  studioapps site remove "$SITE_NAME" || true
  compose down
  rm -f /usr/local/bin/bookings /etc/cron.daily/bookings-backup
  echo "Bookings is uninstalled. Its data and backups are still in $BOOKINGS_DIR;"
  echo "delete that folder too if you no longer need them."
  echo "The shared Caddy keeps running for any other Studio apps (studioapps sites)."
}

restore() {
  local file=${1:-} work answer
  [ -f "$file" ] || { echo "Usage: bookings restore backups/bookings-....tar.gz" >&2; exit 1; }
  printf 'This replaces ALL current Bookings data with %s. A backup of the current data is made first.\nType "restore" to continue: ' "$file"
  read -r answer
  [ "$answer" = "restore" ] || { echo "Cancelled."; exit 1; }
  backup
  work=$(mktemp -d)
  tar -xzf "$file" -C "$work"
  compose stop app
  mkdir -p data/main/bookings
  rm -f data/main/bookings/bookings.db data/main/bookings/bookings.db-wal data/main/bookings/bookings.db-shm
  cp "$work"/backups/snapshot-*.db data/main/bookings/bookings.db
  if [ -f "$work/secret.key" ]; then cp "$work/secret.key" data/secret.key && chmod 600 data/secret.key; fi
  chown -R 10001:10001 data
  rm -rf "$work"
  compose start app
  echo "Restored. Open https://$(domain)"
}

case ${1:-help} in
  status)
    compose ps
    printf '\nAddress: https://%s\n' "$(domain)"
    curl -fsS --max-time 5 "https://$(domain)/api/v1/health" && echo || echo "Not answering at https://$(domain) yet."
    printf '\nThe shared Caddy:\n'
    studioapps sites || true
    ;;
  logs)
    case ${2:-app} in
      caddy) docker logs -f --tail 200 studioapps-edge ;;
      access) tail -n 200 -f "$EDGE_DIR/data/logs/$SITE_NAME.log" ;;
      *) compose logs -f --tail 200 app ;;
    esac
    ;;
  update)
    backup
    compose pull --ignore-pull-failures  # an image built on this server has nothing to pull
    compose up -d --remove-orphans
    docker image prune -f >/dev/null
    echo "Updated. The database is migrated automatically on start."
    ;;
  backup) shift; backup "$@" ;;
  restore) shift; restore "$@" ;;
  restart) compose restart ;;
  stop) compose stop ;;
  start) compose up -d ;;
  reset-password) compose exec -T app bookings reset-password --email "${2:?Usage: bookings reset-password EMAIL}" ;;
  two-factor-off) compose exec -T app bookings two-factor-off "${2:?Usage: bookings two-factor-off EMAIL}" ;;
  uninstall) uninstall ;;
  version) compose exec -T app python -c "import studioapps.bookings as t; print(t.__version__)" ;;
  help|--help|-h) usage ;;
  *) usage; exit 1 ;;
esac
EOF
}

# ---------------------------------------------------------------------------

start() {
  step "Starting Bookings"
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would run docker compose pull and up)${reset}"; return; fi
  (cd "$DIR" && docker compose pull --quiet --ignore-pull-failures && docker compose up -d --remove-orphans) \
    || die "Starting failed. See: cd $DIR && docker compose logs"
  ok "Bookings is running"
}

wait_for_https() {
  [ "$DRY_RUN" -eq 1 ] && return
  say "Waiting for the HTTPS certificate (usually under a minute)..."
  local i tries=${BOOKINGS_HTTPS_WAIT:-60}  # install/server-test.sh checks for itself
  for i in $(seq 1 "$tries"); do
    if curl -fsS --max-time 5 "https://$DOMAIN/api/v1/health" >/dev/null 2>&1; then
      ok "Running at https://$DOMAIN"
      return
    fi
    sleep 3
    [ $((i % 10)) -eq 0 ] && say "${dim}still waiting...${reset}"
  done
  warn "Bookings started, but https://$DOMAIN isn't answering yet."
  say "Check the domain's A record, and that ports 80 and 443 are open in your provider's firewall."
  say "Then see what the shared Caddy says: bookings logs caddy"
}

finish() {
  printf '\n%sBookings is installed.%s\n\n' "$bold" "$reset"
  if [ "$EXISTING" -eq 1 ]; then
    say "  Open ${bold}https://$DOMAIN${reset} and log in as usual."
  else
    say "  Open ${bold}https://$DOMAIN${reset} to create your account. Do it now:"
    say "  the first person to open it becomes the owner."
  fi
  say ""
  say "  Useful commands:  bookings status | logs | update | backup"
  say "  Your data:        $DIR/data   (backed up daily to $DIR/backups)"
  say "  The shared Caddy: studioapps sites   (other Studio apps can now join this server)"
  say ""
}

main() {
  parse_args "$@"
  move_old_install
  load_existing
  printf '%sBookings installer%s\n' "$bold" "$reset"
  check_system
  check_internet
  choose_domain
  install_docker
  check_dns
  install_edge
  ensure_edge || die "The shared Caddy didn't start (see above)."
  write_files
  install_command
  start
  add_site
  wait_for_https
  finish
}

main "$@"
