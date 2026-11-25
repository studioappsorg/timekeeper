"""
BookingStudio ·
server/bookingstudio/studio.py

"Sign in with Studio": signing in through StudioHub, the Studio Apps sign-in service.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
from typing import Any


def public_config(conn: sqlite3.Connection) -> dict[str, Any]:
    """What the login screen needs to know (nothing secret)."""
    return {"enabled": False}
