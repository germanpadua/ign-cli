# SPDX-License-Identifier: MIT
"""Shared command runtime helpers (HTTP client factory and dry-run output)."""

from __future__ import annotations

from typing import Any

from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.http import HttpClient
from ign_cli.output import build_envelope, emit_success


def make_http_client(config: Config) -> HttpClient:
    """Create a configured HttpClient backed by DiskCache."""
    cache = DiskCache(config.cache_dir, enabled=not config.no_cache)
    return HttpClient(config, cache=cache)


def emit_dry_run(
    command: str,
    *,
    method: str,
    url: str,
    params: dict[str, Any] | None = None,
    json_body: Any = None,
    source: str,
    attribution: str,
    config: Config,
    extra: dict[str, Any] | None = None,
) -> None:
    """Emit a standardized dry-run envelope without making any network call."""
    item: dict[str, Any] = {
        "dry_run": True,
        "method": method,
        "url": url,
    }
    if params is not None:
        item["params"] = params
    if json_body is not None:
        item["json_body"] = json_body
    if extra:
        item.update(extra)

    envelope = build_envelope(
        command,
        [item],
        source=source,
        attribution=attribution,
        elapsed_ms=0,
        cached=False,
    )
    emit_success(envelope, config.format)
