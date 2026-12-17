# SPDX-License-Identifier: MIT
"""CLI command: ign quakes."""

from __future__ import annotations

import math

import click

from ign_cli.adapters.sismologia import (
    SISMOLOGIA_HOST,
    SISMOLOGIA_RSS_URL,
    SismologiaAdapter,
)
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.output import build_envelope, emit_success


def _parse_last_days(raw: str) -> int:
    cleaned = raw.strip().lower().removesuffix("d")
    try:
        days = int(cleaned)
    except ValueError as exc:
        raise UsageError(
            f"Valor inválido para --last: {raw!r}",
            hint="Usa un entero positivo con sufijo opcional 'd' (ej. 3d, 7d).",
        ) from exc
    if days <= 0 or days > 10:
        raise UsageError(
            f"--last fuera de rango [1, 10] días: {raw!r}",
            hint="El feed oficial solo cubre los últimos 10 días (usa --last 1d..10d).",
        )
    return days


@click.command(name="quakes")
@click.option(
    "--min-mag",
    type=float,
    default=None,
    help="Magnitud mínima (filtrado en cliente).",
)
@click.option(
    "--limit",
    type=int,
    default=None,
    help="Número máximo de eventos a devolver.",
)
@click.option(
    "--last",
    type=str,
    default=None,
    help="Ventana temporal hacia atrás dentro de los últimos 10 días (ej. 3d).",
)
@common_options
def quakes_cmd(
    config: Config,
    min_mag: float | None,
    limit: int | None,
    last: str | None,
) -> None:
    """Consulta los terremotos recientes en España (últimos 10 días, GeoRSS IGN).

    Ejemplo:

      ign quakes --min-mag 3.0 --limit 10
    """
    if min_mag is not None and not math.isfinite(min_mag):
        raise UsageError(f"--min-mag debe ser un número finito: {min_mag!r}")
    if limit is not None and limit <= 0:
        raise UsageError(f"--limit debe ser mayor que 0: {limit}")
    last_days = _parse_last_days(last) if last is not None else None

    if config.dry_run:
        emit_dry_run(
            "quakes",
            method="GET",
            url=SISMOLOGIA_RSS_URL,
            source=SISMOLOGIA_HOST,
            attribution=default_attribution(),
            config=config,
        )
        return

    with make_http_client(config) as client:
        events, resp = SismologiaAdapter(client).get_recent_quakes(
            min_mag=min_mag,
            limit=limit,
            last_days=last_days,
        )

    if not events:
        raise NoDataError(
            "No hay terremotos que cumplan los filtros indicados.",
            hint="El feed oficial solo cubre los últimos 10 días; reduce --min-mag.",
        )

    env = build_envelope(
        "quakes",
        [e.to_dict() for e in events],
        source=SISMOLOGIA_HOST,
        attribution=default_attribution(),
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs="EPSG:4326",
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
