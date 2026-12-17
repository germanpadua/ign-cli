# SPDX-License-Identifier: MIT
"""CLI command: ign transform."""

from __future__ import annotations

import math

import click

from ign_cli.adapters.processes import PROCESSES_HOST, ProcessesAdapter
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import UsageError
from ign_cli.geo import normalize_crs
from ign_cli.output import build_envelope, emit_success


@click.command(name="transform")
@click.option(
    "--from",
    "from_crs",
    required=True,
    type=str,
    help="CRS de origen (ej. 4326 o EPSG:4326).",
)
@click.option(
    "--to",
    "to_crs",
    required=True,
    type=str,
    help="CRS de destino (ej. 25830 o EPSG:25830).",
)
@click.argument("x", type=float)
@click.argument("y", type=float)
@common_options
def transform_cmd(
    config: Config,
    from_crs: str,
    to_crs: str,
    x: float,
    y: float,
) -> None:
    """Transforma un par de coordenadas X Y entre sistemas de referencia.

    En EPSG:4326 el orden es X=longitud Y=latitud.

    Ejemplo:

      ign transform --from 4326 --to 25830 -- -2.46 36.84
    """
    if not (math.isfinite(x) and math.isfinite(y)):
        raise UsageError(f"Coordenadas no finitas: ({x!r}, {y!r})")

    norm_from = normalize_crs(from_crs)
    norm_to = normalize_crs(to_crs)

    if config.dry_run:
        url, payload = ProcessesAdapter.build_transform_payload(
            x, y, from_crs=norm_from, to_crs=norm_to
        )
        emit_dry_run(
            "transform",
            method="POST",
            url=url,
            json_body=payload,
            source=PROCESSES_HOST,
            attribution=default_attribution(),
            config=config,
        )
        return

    with make_http_client(config) as client:
        res, resp = ProcessesAdapter(client).transform_point(
            x, y, from_crs=norm_from, to_crs=norm_to
        )

    env = build_envelope(
        "transform",
        [res.to_dict()],
        source=PROCESSES_HOST,
        attribution=default_attribution(),
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs=norm_to,
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
