# SPDX-License-Identifier: MIT
"""Shared Click decorator allowing global options after any subcommand."""

from __future__ import annotations

import functools
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar, cast

import click

from ign_cli.config import Config, OutputFormat

F = TypeVar("F", bound=Callable[..., Any])


def merge_config(
    base: Config,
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
) -> Config:
    """Merge subcommand-level global flags on top of the root Config."""
    return Config.from_options(
        fmt=fmt if fmt is not None else base.format,
        timeout=timeout if timeout is not None else base.timeout_s,
        retries=retries if retries is not None else base.retries,
        no_cache=no_cache if no_cache is not None else base.no_cache,
        cache_dir=cache_dir if cache_dir is not None else base.cache_dir,
        crs=crs if crs is not None else base.crs,
        provenance=provenance or base.provenance,
        dry_run=dry_run or base.dry_run,
        quiet=quiet or base.quiet,
        verbose=verbose or base.verbose,
    )


def common_options(func: F) -> F:
    """Attach global options to a subcommand and pass the merged Config as first arg."""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        ctx = click.get_current_context()
        base = ctx.obj if isinstance(ctx.obj, Config) else Config.from_options()
        merged = merge_config(
            base,
            fmt=kwargs.pop("_opt_fmt", None),
            timeout=kwargs.pop("_opt_timeout", None),
            retries=kwargs.pop("_opt_retries", None),
            no_cache=kwargs.pop("_opt_no_cache", None),
            cache_dir=kwargs.pop("_opt_cache_dir", None),
            crs=kwargs.pop("_opt_crs", None),
            provenance=bool(kwargs.pop("_opt_provenance", False)),
            dry_run=bool(kwargs.pop("_opt_dry_run", False)),
            quiet=bool(kwargs.pop("_opt_quiet", False)),
            verbose=bool(kwargs.pop("_opt_verbose", False)),
        )
        ctx.obj = merged
        return func(merged, *args, **kwargs)

    options = [
        click.option(
            "--format",
            "_opt_fmt",
            type=click.Choice(["json", "pretty", "ndjson"], case_sensitive=False),
            default=None,
            help="Formato de salida en stdout (json, pretty, ndjson).",
        ),
        click.option(
            "--timeout",
            "_opt_timeout",
            type=float,
            default=None,
            help="Timeout por petición en segundos.",
        ),
        click.option(
            "--retries",
            "_opt_retries",
            type=int,
            default=None,
            help="Reintentos ante 429/5xx/red.",
        ),
        click.option(
            "--no-cache",
            "_opt_no_cache",
            is_flag=True,
            default=None,
            help="Desactiva la caché local.",
        ),
        click.option(
            "--cache-dir",
            "_opt_cache_dir",
            type=click.Path(path_type=Path, file_okay=False),
            default=None,
            help="Directorio de caché local.",
        ),
        click.option(
            "--crs",
            "_opt_crs",
            type=str,
            default=None,
            help="Sistema de referencia (p. ej. EPSG:4326).",
        ),
        click.option(
            "--provenance",
            "_opt_provenance",
            is_flag=True,
            default=False,
            help="Incluye meta.request con datos de la petición HTTP.",
        ),
        click.option(
            "--dry-run",
            "_opt_dry_run",
            is_flag=True,
            default=False,
            help="Muestra método y URL sin ejecutar la petición.",
        ),
        click.option("-q", "--quiet", "_opt_quiet", is_flag=True, default=False, hidden=True),
        click.option("-v", "--verbose", "_opt_verbose", is_flag=True, default=False, hidden=True),
    ]
    decorated: Any = wrapper
    for opt in reversed(options):
        decorated = opt(decorated)
    return cast(F, decorated)
