"""
Timekeeper ·
server/studioapps/timekeeper/errors.py

Errors as RFC 9457 problem details (studioapps.common.problems).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging

from studioapps.common.problems import ProblemError, Problems, not_found

__all__ = ["ProblemError", "install", "not_found", "problems"]

problems = Problems("https://getstudioapps.com/problems/", logging.getLogger("timekeeper"))
install = problems.install
