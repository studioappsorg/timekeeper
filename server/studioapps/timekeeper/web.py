"""
Timekeeper ·
server/studioapps/timekeeper/web.py

Serves the built web app (`web/dist`) from the same server as the API.

Any path that isn't an API address and isn't a file in the build gets `index.html`, so the
app's own routes (/bookings, /book/jane ...) work on reload and from bookmarks. On a hosted
install the app lives under a path (`/timekeeper`); index.html is told where, so its links and
API calls stay under it.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings

router = APIRouter(include_in_schema=False)
_RESERVED = ("api/",)

_NOT_BUILT = """<!doctype html><meta charset="utf-8"><title>Timekeeper</title>
<p style="font:16px system-ui;margin:3em">The Timekeeper API is running,
but the web app hasn't been built. Run <code>npm run build</code> in <code>web/</code>,
or use the Docker image.</p>"""

_index_cache: dict[tuple[str, float, str, bool], str] = {}

_PUBLIC_PAGES = ("book", "manage")
"""Customers' pages, which never show StudioHub's bar."""


def _index(settings: Settings, team_page: bool) -> str:
    """index.html told where the app lives. Behind StudioHub it also says so, and the team's
    pages load the hub's bar (switching apps, signing out), served by the hub at /_hub/bar.js."""
    path = settings.web_dir / "index.html"
    bar = settings.hub and team_page
    key = (str(path), path.stat().st_mtime, settings.base_path, bar)
    if key not in _index_cache:
        base = settings.base_path
        html = path.read_text(encoding="utf-8")
        tag = f'<base href="{base}/"><script>window.__BASE__={json.dumps(base)}</script>'
        if settings.hub:
            tag += "<script>window.__HUB__=true</script>"
        if bar:
            tag += '<script src="/_hub/bar.js" defer></script>'
        if len(_index_cache) > 8:
            _index_cache.clear()
        _index_cache[key] = html.replace("<head>", "<head>" + tag, 1)
    return _index_cache[key]


@router.get("/{path:path}")
def web_app(path: str, request: Request) -> Response:
    if path.startswith(_RESERVED):
        raise StarletteHTTPException(404)  # answered as problem JSON like any other API 404
    settings: Settings = request.app.state.settings
    root = settings.web_dir
    if not (root / "index.html").is_file():
        return HTMLResponse(_NOT_BUILT)
    candidate = (root / path).resolve()
    if path and path != "index.html" and candidate.is_file() and candidate.is_relative_to(root.resolve()):
        return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
    team_page = path.split("/", 1)[0] not in _PUBLIC_PAGES
    return HTMLResponse(_index(settings, team_page), headers={"Cache-Control": "no-cache"})
