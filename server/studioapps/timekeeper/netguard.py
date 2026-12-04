"""
Timekeeper ·
server/studioapps/timekeeper/netguard.py

On hosted installs, addresses that people give Timekeeper to call (webhooks, calendars,
Campaign) must be on the public internet. Otherwise one account could use the server to reach
machines on the host's private network. Self-hosted installs allow private addresses, because a
Nextcloud calendar on the office network is a normal thing to connect.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

from .config import Settings
from .errors import ProblemError


def check(settings: Settings, url: str) -> None:
    if not settings.hosted:
        return
    host = urlsplit(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        raise ProblemError(422, "unknown-host", f"{host} couldn't be found", "Check the address.") from None
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved:
            raise ProblemError(422, "private-address", "That address isn't on the public internet", None)
