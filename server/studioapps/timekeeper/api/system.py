"""
Timekeeper ·
server/studioapps/timekeeper/api/system.py

/api/v1/health

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .. import __version__

router = APIRouter(tags=["System"])


@router.get("/health", summary="Health check")
def health() -> dict[str, Any]:
    """Unauthenticated, and the same for every account. Used by Docker and uptime monitors."""
    return {"status": "ok", "version": __version__}
