"""
Bookings ·
server/studioapps/bookings/cli.py

Command line:

    bookings serve | migrate | backup | reset-password | two-factor-off | account ...

Commands that work on one account use the install's own (self-hosted), or `--account NAME`.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import sqlite3
import sys

from . import tenancy
from .config import Settings
from .db import connect, now, transaction


def _serve(args: argparse.Namespace) -> int:
    import os

    import uvicorn

    if os.environ.get("BOOKINGS_WEB_WATCH") == "1":
        from .devweb import start_watch

        start_watch()

    if os.environ.get("BOOKINGS_EXIT_WITH_LAUNCHER") == "1":
        _exit_with_launcher()

    trusted = os.environ.get("BOOKINGS_TRUSTED_PROXIES", "127.0.0.1")
    uvicorn.run(
        "studioapps.bookings.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        proxy_headers=True,
        forwarded_allow_ips=trusted,
    )
    return 0


def _exit_with_launcher() -> None:
    """Shut down when the launcher that started us goes (scripts/dev.mjs, used by VS Code's F5).

    The launcher holds our stdin open; when it stops, however it stops, stdin reaches its end
    and we shut down as if Ctrl+C had been pressed, so the port is free for the next F5.
    """
    import _thread
    import signal
    import threading

    def watch() -> None:
        while sys.stdin.read(4096):
            pass
        _thread.interrupt_main(signal.SIGINT)

    threading.Thread(target=watch, name="exit-with-launcher", daemon=True).start()


def _account(args: argparse.Namespace, settings: Settings) -> str:
    name: str = args.account or settings.account
    if settings.hosted and not args.account:
        raise SystemExit("This is a hosted install: say which account with --account NAME.")
    if not tenancy.exists(settings, name) and settings.hosted:
        raise SystemExit(f"There's no account called {name}.")
    tenancy.ready(settings, name)
    return name


def _backup(args: argparse.Namespace) -> int:
    """A consistent copy of an account's database while the app keeps running (SQLite's online
    backup)."""
    from pathlib import Path

    settings = Settings.from_env()
    account = _account(args, settings)
    stamp = now()[:19].replace(":", "")
    target = Path(args.path) if args.path else settings.backup_dir(account) / f"bookings-{stamp}.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    source = connect(settings.database_path(account))
    destination = sqlite3.connect(target)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    print(target)
    return 0


def _migrate(args: argparse.Namespace) -> int:
    from .db import migrate

    settings = Settings.from_env()
    names = tenancy.all_accounts(settings) or [settings.account]
    for name in names:
        applied = migrate(settings, name)
        print(f"{name}: " + ("applied " + ", ".join(applied) if applied else "up to date"))
    return 0


def _reset_password(args: argparse.Namespace) -> int:
    import secrets

    from .people import end_other_sessions, hash_password
    from .schemas import normalise_email

    settings = Settings.from_env()
    account = _account(args, settings)
    conn = connect(settings.database_path(account))
    password = secrets.token_urlsafe(12)
    with transaction(conn):
        row = conn.execute("SELECT id FROM users WHERE email = ?", (normalise_email(args.email),)).fetchone()
        if row:
            conn.execute(
                "UPDATE users SET password_hash = ?, signs_in_with = 'password' WHERE id = ?",
                (hash_password(password), row["id"]),
            )
            end_other_sessions(conn, row["id"], None)
    conn.close()
    if not row:
        print("No one with that email address.", file=sys.stderr)
        return 1
    print(f"New password for {args.email}:\n\n    {password}\n\nAsk them to change it after logging in.")
    return 0


def _two_factor_off(args: argparse.Namespace) -> int:
    from . import store, twofactor
    from .schemas import normalise_email

    settings = Settings.from_env()
    account = _account(args, settings)
    conn = connect(settings.database_path(account))
    with transaction(conn):
        row = conn.execute("SELECT id FROM users WHERE email = ?", (normalise_email(args.email),)).fetchone()
        if row:
            conn.execute("UPDATE users SET two_factor = 0 WHERE id = ?", (row["id"],))
            twofactor.forget_devices(conn, row["id"])
            store.put(conn, twofactor.REQUIRE_KEY, False)
    conn.close()
    if not row:
        print("No one with that email address.", file=sys.stderr)
        return 1
    print(f"Two-factor login is off for {args.email} (and no longer required for everyone).")
    return 0


def _account_create(args: argparse.Namespace) -> int:
    import secrets

    from . import people, store
    from .schemas import normalise_email

    settings = Settings.from_env()
    name = args.name.strip().lower()
    if not tenancy.valid_name(name):
        print("Use lower-case letters, digits and hyphens (it becomes the address).", file=sys.stderr)
        return 1
    if tenancy.exists(settings, name):
        print(f"{name} already exists.", file=sys.stderr)
        return 1
    tenancy.create(settings, name)
    password = secrets.token_urlsafe(12)
    conn = connect(settings.database_path(name))
    with transaction(conn):
        people.create_user(
            conn,
            email=normalise_email(args.owner_email),
            name=args.owner_name or "",
            password=password,
            role="owner",
        )
        store.put(conn, "organisation", {**store.organisation(conn), "name": args.title or name})
    conn.close()
    print(f"Made {name} at {settings.public_url(name)}\nOwner: {args.owner_email}\nPassword: {password}")
    return 0


def _account_list(_: argparse.Namespace) -> int:
    for name in tenancy.all_accounts(Settings.from_env()):
        print(name)
    return 0


def _account_delete(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    if not tenancy.exists(settings, args.name):
        print(f"There's no account called {args.name}.", file=sys.stderr)
        return 1
    if args.confirm != args.name:
        print(f"To delete it and everything in it, add --confirm {args.name}", file=sys.stderr)
        return 1
    tenancy.delete(settings, args.name)
    print(f"Deleted {args.name}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bookings")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="Run the web app and API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    serve.set_defaults(run=_serve)

    commands.add_parser("migrate", help="Apply database migrations to every account").set_defaults(run=_migrate)

    backup = commands.add_parser("backup", help="Copy an account's database to a backup file")
    backup.add_argument("path", nargs="?", help="Where to write it (default: the account's backups folder)")
    backup.add_argument("--account")
    backup.set_defaults(run=_backup)

    reset = commands.add_parser("reset-password", help="Give someone a new password")
    reset.add_argument("--email", required=True)
    reset.add_argument("--account")
    reset.set_defaults(run=_reset_password)

    off = commands.add_parser("two-factor-off", help="Turn off someone's two-factor login")
    off.add_argument("email")
    off.add_argument("--account")
    off.set_defaults(run=_two_factor_off)

    account = commands.add_parser("account", help="Accounts on a hosted install")
    acts = account.add_subparsers(dest="action", required=True)
    create = acts.add_parser("create", help="Make an account and its owner")
    create.add_argument("name")
    create.add_argument("--owner-email", required=True)
    create.add_argument("--owner-name", default="")
    create.add_argument("--title", default="", help="The organisation's name")
    create.set_defaults(run=_account_create)
    acts.add_parser("list", help="List accounts").set_defaults(run=_account_list)
    delete = acts.add_parser("delete", help="Delete an account and everything in it")
    delete.add_argument("name")
    delete.add_argument("--confirm", default="")
    delete.set_defaults(run=_account_delete)

    args = parser.parse_args(argv)
    Settings.from_env().move_old_folders()  # Timekeeper's, once (0.17.0)
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
