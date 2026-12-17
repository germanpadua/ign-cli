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


class UsageError(IgnCliError):
    """Invalid CLI arguments, coordinates, or local usage."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="USAGE",
            message=message,
            exit_code=ExitCode.USAGE,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )


class NoDataError(IgnCliError):
    """Valid request returned no results or out-of-coverage sentinel."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="NO_DATA",
            message=message,
            exit_code=ExitCode.NO_DATA,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )


class NetworkError(IgnCliError):
    """Transport-level connection or DNS failure."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="NETWORK",
            message=message,
            exit_code=ExitCode.NETWORK,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )


class RequestTimeoutError(IgnCliError):
    """HTTP request timed out after configured retries."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="TIMEOUT",
            message=message,
            exit_code=ExitCode.NETWORK,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )


class UpstreamError(IgnCliError):
    """Upstream returned 4xx/5xx or HTTP 200 with embedded error payload."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="UPSTREAM_ERROR",
            message=message,
            exit_code=ExitCode.UPSTREAM,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )


class RateLimitedError(IgnCliError):
    """Upstream returned 429 and retries were exhausted."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="RATE_LIMITED",
            message=message,
            exit_code=ExitCode.BLOCKED,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )


class BlockedError(IgnCliError):
    """Access blocked by upstream (403 / CAPTCHA / anti-bot)."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="BLOCKED",
            message=message,
            exit_code=ExitCode.BLOCKED,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )


class SchemaChangedError(IgnCliError):
    """Upstream response structure or Content-Type did not match expectations."""

    def __init__(
        self,
        message: str,
        *,
        detail: str | None = None,
        hint: str | None = None,
        upstream: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="SCHEMA_CHANGED",
            message=message,
            exit_code=ExitCode.SCHEMA_CHANGED,
            detail=detail,
            hint=hint,
            upstream=upstream or {},
        )
