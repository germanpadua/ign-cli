# SPDX-License-Identifier: MIT
"""Runtime configuration from environment variables and CLI flags."""

from __future__ import annotations

import math
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ign_cli import __version__
from ign_cli.errors import UsageError
from ign_cli.geo.crs import normalize_crs

OutputFormat = Literal["json", "pretty", "ndjson"]


def resolve_cache_dir(
    explicit: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Path:
    """Resolve the XDG cache directory for ign-cli."""
    if explicit is not None:
        return explicit
    environ = env if env is not None else os.environ
    if env_dir := environ.get("IGN_CLI_CACHE_DIR"):
        return Path(env_dir)
    if xdg_cache := environ.get("XDG_CACHE_HOME"):
        return Path(xdg_cache) / "ign-cli"
    return Path.home() / ".cache" / "ign-cli"


def default_output_format(is_tty: bool | None = None) -> Literal["json", "pretty"]:
    """Use compact JSON when piped/non-TTY and indented JSON when interactive."""
    tty = sys.stdout.isatty() if is_tty is None else is_tty
    return "pretty" if tty else "json"


def _parse_bool_env(raw: str | None) -> bool:
    if raw is None:
        return False
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    """Immutable runtime configuration passed via Click context."""

    format: OutputFormat = "json"
    timeout_s: float = 30.0
    connect_timeout_s: float = 10.0
    retries: int = 2
    pause_s: float = 0.5
    no_cache: bool = False
    cache_dir: Path = Path.home() / ".cache" / "ign-cli"
    crs: str = "EPSG:4326"
    provenance: bool = False
    dry_run: bool = False
    quiet: bool = False
    verbose: bool = False
    max_json_bytes: int = 5 * 1024 * 1024
    max_binary_bytes: int = 20 * 1024 * 1024
    user_agent: str = f"ign-cli/{__version__} (https://github.com/germanpadua/ign-cli)"

    @classmethod
    def from_options(
        cls,
        *,
        fmt: OutputFormat | None = None,
        timeout: float | None = None,
        retries: int | None = None,
        no_cache: bool | None = None,
        cache_dir: Path | None = None,
        crs: str | None = None,
        provenance: bool = False,
        dry_run: bool = False,
        quiet: bool = False,
        verbose: bool = False,
        env: Mapping[str, str] | None = None,
        is_tty: bool | None = None,
    ) -> Config:
        """Build Config from explicit CLI flags with environment variable fallbacks."""
        environ = env if env is not None else os.environ

        resolved_fmt: OutputFormat = (
            fmt if fmt is not None else default_output_format(is_tty=is_tty)
        )

        if timeout is not None:
            resolved_timeout = timeout
        elif raw_timeout := environ.get("IGN_CLI_TIMEOUT"):
            try:
                resolved_timeout = float(raw_timeout)
            except ValueError as exc:
                raise UsageError(f"IGN_CLI_TIMEOUT inválido: {raw_timeout!r}") from exc
        else:
            resolved_timeout = 30.0

        if not math.isfinite(resolved_timeout) or resolved_timeout <= 0:
            raise UsageError(
                f"El timeout debe ser un número finito mayor que 0: {resolved_timeout}",
                hint="Usa --timeout 30",
            )

        if retries is not None:
            resolved_retries = retries
        elif raw_retries := environ.get("IGN_CLI_RETRIES"):
            try:
                resolved_retries = int(raw_retries)
            except ValueError as exc:
                raise UsageError(f"IGN_CLI_RETRIES inválido: {raw_retries!r}") from exc
        else:
            resolved_retries = 2

        if resolved_retries < 0:
            raise UsageError(f"El número de reintentos no puede ser negativo: {resolved_retries}")

        resolved_no_cache = (
            no_cache if no_cache is not None else _parse_bool_env(environ.get("IGN_CLI_NO_CACHE"))
        )
        resolved_cache_dir = resolve_cache_dir(explicit=cache_dir, env=environ)

        raw_crs = crs if crs is not None else environ.get("IGN_CLI_CRS", "EPSG:4326")
        resolved_crs = normalize_crs(raw_crs)

        return cls(
            format=resolved_fmt,
            timeout_s=resolved_timeout,
            retries=resolved_retries,
            no_cache=resolved_no_cache,
            cache_dir=resolved_cache_dir,
            crs=resolved_crs,
            provenance=provenance,
            dry_run=dry_run,
            quiet=quiet,
            verbose=verbose,
        )
