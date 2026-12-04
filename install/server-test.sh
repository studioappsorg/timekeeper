#!/usr/bin/env bash
# Runs the real installer against Docker and the shared Caddy (studio-edge).
#
#   sudo install/server-test.sh --image IMAGE --i-understand [--edge-script FILE]
#
# It takes over ports 80 and 443, the studioapps network, the timekeeper compose project and
# /usr/local/bin/{timekeeper,studioapps}, so run it only on a throwaway VM, never on a server in
# use. IMAGE is a Timekeeper image to install (for example ghcr.io/studioappsorg/timekeeper:0.11.0,
# or one built from this repo with: docker build -f server/Dockerfile -t timekeeper-test .).
# The caddy:2.10 image must be available.
#
# Sites are served with Caddy's own certificate authority ("tls internal"), so nothing here
# needs a real domain or Let's Encrypt.
#
# Copyright (c) 2026 Gavin Melhuish
# MIT License; see LICENSE in the project root.
# SPDX-License-Identifier: MIT
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
INSTALLER="$HERE/install.sh"
IMAGE=""; EDGE_SCRIPT=""; SURE=0
while [ $# -gt 0 ]; do
  case $1 in
    --image) IMAGE=$2; shift 2 ;;
    --edge-script) EDGE_SCRIPT=$2; shift 2 ;;
    --i-understand) SURE=1; shift ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
[ -n "$IMAGE" ] || { echo "Give the Timekeeper image to install: --image IMAGE" >&2; exit 2; }
[ "$SURE" = 1 ] || { echo "This takes over Docker, ports 80/443 and /usr/local/bin. Add --i-understand on a throwaway VM." >&2; exit 2; }
[ "$(id -u)" = 0 ] || { echo "Run it as root (sudo)." >&2; exit 2; }

WORK=$(mktemp -d)
export STUDIOAPPS_EDGE_DIR="$WORK/edge"
export TIMEKEEPER_SKIP_INTERNET_CHECK=1 TIMEKEEPER_HTTPS_WAIT=2
DIR="$WORK/timekeeper"
DB="$DIR/data/main/timekeeper/timekeeper.db"
PASSED=0

ok() { PASSED=$((PASSED + 1)); printf '  \033[32mok\033[0m %s\n' "$*"; }
bad() { printf '  \033[31mFAILED\033[0m %s\n' "$*" >&2; exit 1; }

reset_server() {
  docker rm -f studioapps-edge t-other t-squatter >/dev/null 2>&1 || true
  docker ps -aq --filter "label=com.docker.compose.project=timekeeper" | xargs -r docker rm -f >/dev/null 2>&1 || true
  docker network rm studioapps timekeeper_default >/dev/null 2>&1 || true
  rm -rf "${WORK:?}/edge" "${WORK:?}/timekeeper"
  rm -f /usr/local/bin/timekeeper /usr/local/bin/studioapps /etc/cron.daily/timekeeper-backup
}
trap 'reset_server; rm -rf "${WORK:?}"' EXIT

edge_args=()
[ -n "$EDGE_SCRIPT" ] && edge_args=(--edge-script "$EDGE_SCRIPT")
install_new() {
  bash "$INSTALLER" --domain book.test --yes --skip-dns-check --dir "$DIR" --image "$IMAGE" \
    --caddy-extra "tls internal" "${edge_args[@]}"
}
# What https://HOST answers on this machine (127.0.0.1).
answer() { curl -sk --noproxy '*' --max-time 5 --resolve "$1:443:127.0.0.1" "https://$1${2:-/api/v1/health}"; }
wait_answer() {
  local _
  for _ in $(seq 1 30); do answer "$1" | grep -q "${2:-\"status\":\"ok\"}" && return 0; sleep 1; done
  return 1
}
other_app() { # another Studio app on the shared Caddy, at other.test
  docker rm -f t-other >/dev/null 2>&1 || true
  docker run -d --name t-other --network studioapps --network-alias other-app caddy:2.10 \
    caddy respond --listen :8080 "the other app" >/dev/null
  printf 'other.test {\n\timport studio other\n\ttls internal\n\treverse_proxy other-app:8080\n}\n' >"$WORK/other.caddy"
  studioapps site add other --file "$WORK/other.caddy" >/dev/null
}

reset_server
mkdir -p "$WORK"

echo "A fresh install"
install_new >"$WORK/out.log" 2>&1 || { tail -20 "$WORK/out.log"; bad "the installer failed"; }
wait_answer book.test || bad "https://book.test didn't answer"
ok "answers at https://book.test through the shared Caddy"
grep -q '^  caddy:' "$DIR/compose.yml" && bad "compose.yml has its own Caddy"
docker ps --format '{{.Names}} {{.Ports}}' | grep -v studioapps-edge | grep -q ':443->' && bad "something other than the shared Caddy holds 443"
ok "no Caddy of its own; only the shared Caddy holds ports 80 and 443"
studioapps sites | grep -q 'timekeeper .*book.test .*timekeeper-app:8080' || bad "studioapps sites doesn't list it"
ok "studioapps sites lists it"
[ "$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' timekeeper-app-1 | sed -n 's/^TIMEKEEPER_TRUSTED_PROXIES=//p')" = "172.31.250.2" ] \
  || bad "the app doesn't trust only the shared Caddy"
ok "trusts forwarded addresses from 172.31.250.2 only"
answer book.test /book/ | grep -q '<title>Timekeeper</title>' || bad "the booking page doesn't load"
ok "the booking page loads"
[ -f "$DB" ] || bad "the account's database isn't at $DB"
ok "the account's database is in data/main/timekeeper/"

echo "Backing up and restoring"
# The secret key is made the first time something is stored encrypted (an email password, say).
docker exec timekeeper-app-1 python -c "from studioapps.timekeeper import config, secretbox; secretbox.encrypt(config.Settings.from_env(), 'x')"
timekeeper backup >"$WORK/out.log" 2>&1 || { cat "$WORK/out.log"; bad "backup failed"; }
backup_file=$(find "$DIR/backups" -name 'timekeeper-*.tar.gz' | head -n 1)
if [ -z "$backup_file" ] || ! tar -tzf "$backup_file" | grep -q 'secret.key'; then bad "the backup has no secret key"; fi
ok "a backup holds the database and the secret key"
echo restore | timekeeper restore "$backup_file" >"$WORK/out.log" 2>&1 || { tail -20 "$WORK/out.log"; bad "restore failed"; }
wait_answer book.test || bad "it doesn't answer after restoring"
ok "restores, and answers again"

echo "Running it again"
key_before=$(sha256sum "$DIR/data/secret.key")
install_new >"$WORK/out.log" 2>&1 || { tail -20 "$WORK/out.log"; bad "the second run failed"; }
wait_answer book.test || bad "it stopped answering after a second run"
[ -f "$DB" ] && [ "$(sha256sum "$DIR/data/secret.key")" = "$key_before" ] || bad "the second run replaced the data"
ok "a second run keeps the data and keeps answering"

echo "Sharing the server"
other_app
wait_answer other.test "the other app" || bad "the other app doesn't answer"
wait_answer book.test || bad "Timekeeper stopped answering when another app joined"
ok "another app and Timekeeper both answer, at their own addresses"
install_new >"$WORK/out.log" 2>&1 || { tail -20 "$WORK/out.log"; bad "re-running beside another app failed"; }
wait_answer other.test "the other app" || bad "re-running Timekeeper's installer broke the other app"
ok "re-running Timekeeper's installer leaves the other app alone"

echo "Uninstalling"
echo uninstall | timekeeper uninstall >"$WORK/out.log" 2>&1 || { tail -20 "$WORK/out.log"; bad "uninstall failed"; }
studioapps sites | grep -q '^timekeeper ' && bad "the site is still on the shared Caddy"
[ -f "$DB" ] || bad "uninstall deleted the data"
wait_answer other.test "the other app" || bad "uninstalling Timekeeper broke the other app"
ok "takes the site off, keeps the data, and the other app carries on"

echo "Something else on port 443"
reset_server
mkdir -p "$WORK"
docker run -d --name t-squatter -p 443:443 caddy:2.10 caddy respond --listen :443 squatter >/dev/null
if install_new >"$WORK/out.log" 2>&1; then bad "the installer should have stopped"; fi
grep -q "t-squatter is using ports 80 and 443" "$WORK/out.log" || { tail -20 "$WORK/out.log"; bad "it didn't name what holds the port"; }
[ ! -f "$DIR/compose.yml" ] || bad "it went ahead and wrote the setup"
ok "stops, names the container holding the port, and changes nothing"

printf '\n\033[32m%s checks passed\033[0m\n' "$PASSED"
