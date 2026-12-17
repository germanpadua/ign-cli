# SPDX-License-Identifier: MIT
"""Exit codes and structured error types for ign-cli."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class ExitCode(IntEnum):
    """Stable process exit codes aligned with Reforma Digital CLIs."""

    OK = 0
    INTERNAL = 1
    USAGE = 2
    NO_DATA = 3
    NETWORK = 4
    UPSTREAM = 5
    BLOCKED = 6
    SCHEMA_CHANGED = 7
    INTERRUPTED = 130


@dataclass
class IgnCliError(Exception):
    """Structured error serialized to stderr as JSON."""

    code: str
    message: str
    exit_code: ExitCode = ExitCode.INTERNAL
    detail: str | None = None
    hint: str | None = None
    upstream: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"

    def to_error_dict(self) -> dict[str, Any]:
        """Return the canonical stderr JSON error payload."""
        err: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
        }
        if self.detail is not None:
            err["detail"] = self.detail
        if self.hint is not None:
            err["hint"] = self.hint
        if self.upstream:
            err["upstream"] = self.upstream
        return {"error": err}
