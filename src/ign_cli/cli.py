# SPDX-License-Identifier: MIT
"""Root Click CLI group and global options for ign-cli."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import click

from ign_cli import CONTRACTS_VERIFIED_AT, __version__
from ign_cli.commands.agents import describe_cmd, mcp_cmd
from ign_cli.commands.bounds import bounds_cmd
from ign_cli.commands.cadastre import buildings_cmd, parcel_cmd
from ign_cli.commands.catalog import geocode_cmd, landcover_cmd, reverse_cmd
from ign_cli.commands.dem import dem_cmd
from ign_cli.commands.elevation import elevation_cmd
from ign_cli.commands.map import map_cmd
from ign_cli.commands.ortho import ortho_cmd
from ign_cli.commands.profile import profile_cmd
from ign_cli.commands.providers import providers_cmd
from ign_cli.commands.quakes import quakes_cmd
from ign_cli.commands.search import search_cmd
from ign_cli.commands.terrain import terrain_cmd
from ign_cli.commands.timeline import atlas_cmd, timeline_cmd
from ign_cli.commands.transform import transform_cmd
from ign_cli.config import Config, OutputFormat
from ign_cli.errors import ExitCode, IgnCliError, UsageError
from ign_cli.output import (
    emit_diagnostics,
    emit_error,
    reset_diagnostics_sink,
    set_diagnostics_sink,
)


class IgnGroup(click.Group):
    """Click group that maps IgnCliError and UsageError to JSON on stderr."""

    def resolve_command(
        self, ctx: click.Context, args: list[str]
    ) -> tuple[str | None, click.Command | None, list[str]]:
        if args[:2] == ["ortho", "timeline"]:
            return "timeline", timeline_cmd, args[2:]
        return super().resolve_command(ctx, args)

    def main(
        self,
        args: Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        **extra: Any,
    ) -> Any:
        effective_args = list(args) if args is not None else sys.argv[1:]
        if not effective_args:
            with self.make_context(prog_name or "ign", [], resilient_parsing=True) as ctx:
                click.echo(ctx.get_help())
            if standalone_mode:
                sys.exit(0)
            return 0
        diag_sink: list[dict[str, Any]] = []
        sink_token = set_diagnostics_sink(diag_sink)
        try:
            result = super().main(
                args=effective_args,
                prog_name=prog_name,
                complete_var=complete_var,
                standalone_mode=False,
                **extra,
            )
            emit_diagnostics(diag_sink)
            return result
        except click.exceptions.Exit as exc:
            if standalone_mode:
                sys.exit(exc.exit_code)
            return exc.exit_code
        except IgnCliError as exc:
            emit_error(exc, diagnostics=diag_sink or None)
            if standalone_mode:
                sys.exit(int(exc.exit_code))
            raise
        except click.ClickException as exc:
            err = UsageError(exc.format_message())
            emit_error(err, diagnostics=diag_sink or None)
            if standalone_mode:
                sys.exit(int(err.exit_code))
            raise err from exc
        except (KeyboardInterrupt, click.Abort):
            interrupted_err = IgnCliError(
                code="INTERRUPTED",
                message="Operación interrumpida por el usuario.",
                exit_code=ExitCode.INTERRUPTED,
            )
            emit_error(interrupted_err, diagnostics=diag_sink or None)
            if standalone_mode:
                sys.exit(int(ExitCode.INTERRUPTED))
            raise
        except Exception as exc:
            internal_err = IgnCliError(
                code="INTERNAL",
                message="Error interno inesperado.",
                exit_code=ExitCode.INTERNAL,
                detail=f"{type(exc).__name__}: {exc}",
            )
            emit_error(internal_err, diagnostics=diag_sink or None)
            if standalone_mode:
                sys.exit(int(ExitCode.INTERNAL))
            raise
        finally:
            reset_diagnostics_sink(sink_token)


@click.group(
    cls=IgnGroup,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(
    version=__version__,
    prog_name="ign",
    message=f"%(prog)s %(version)s (contracts verified {CONTRACTS_VERIFIED_AT})",
)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["json", "pretty", "ndjson"], case_sensitive=False),
    default=None,
    help="Formato de salida en stdout (por defecto json si no es TTY, pretty si es TTY).",
)
@click.option(
    "--timeout",
    type=float,
    default=None,
    help="Timeout por petición en segundos (por defecto 30).",
)
@click.option(
    "--retries",
    type=int,
    default=None,
    help="Reintentos ante 429/5xx/red (por defecto 2).",
)
@click.option(
    "--no-cache",
    is_flag=True,
    default=None,
    help="Desactiva la caché local para esta invocación.",
)
@click.option(
    "--cache-dir",
    type=click.Path(path_type=Path, file_okay=False),
    default=None,
    help="Directorio de caché local (por defecto XDG).",
)
@click.option(
    "--crs",
    type=str,
    default=None,
    help="Sistema de referencia de entrada (p. ej. EPSG:4326 o EPSG:25830).",
)
@click.option(
    "--provenance",
    is_flag=True,
    default=False,
    help="Incluye metadatos ampliados de la petición HTTP en meta.request.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Muestra método y URL sin ejecutar la petición de red.",
)
@click.option(
    "-q",
    "--quiet",
    is_flag=True,
    default=False,
    help="Suprime los diagnósticos de --verbose en stderr (no altera errores ni stdout).",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    default=False,
    help="Emite diagnósticos HTTP en JSON por stderr (anulado por --quiet).",
)
@click.pass_context
def main(
    ctx: click.Context,
    fmt: OutputFormat | None,
    timeout: float | None,
    retries: int | None,
    no_cache: bool | None,
    cache_dir: Path | None,
    crs: str | None,
    provenance: bool,
    dry_run: bool,
    quiet: bool,
    verbose: bool,
) -> None:
    """Agent-first CLI for official Spanish geospatial services (IGN, CNIG, IDEE)."""
    ctx.obj = Config.from_options(
        fmt=fmt,
        timeout=timeout,
        retries=retries,
        no_cache=no_cache,
        cache_dir=cache_dir,
        crs=crs,
        provenance=provenance,
        dry_run=dry_run,
        quiet=quiet,
        verbose=verbose,
    )


main.add_command(elevation_cmd)
main.add_command(profile_cmd)
main.add_command(bounds_cmd)
main.add_command(map_cmd)
main.add_command(ortho_cmd)
main.add_command(transform_cmd)
main.add_command(search_cmd)
main.add_command(dem_cmd)
main.add_command(quakes_cmd)

main.add_command(geocode_cmd)
main.add_command(reverse_cmd)
main.add_command(landcover_cmd)
main.add_command(terrain_cmd)
main.add_command(describe_cmd)
main.add_command(mcp_cmd)
main.add_command(timeline_cmd)
main.add_command(atlas_cmd)
main.add_command(providers_cmd)
main.add_command(parcel_cmd)
main.add_command(buildings_cmd)
