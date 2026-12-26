# SPDX-License-Identifier: MIT
"""CLI command: ign profile."""

from __future__ import annotations

from pathlib import Path

import click

from ign_cli.adapters.processes import PROCESSES_HOST, ProcessesAdapter
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.geo import parse_lat_lon_pair, validate_lat_lon
from ign_cli.geo.tracks import read_track, sample
from ign_cli.models import ProfilePoint
from ign_cli.output import build_envelope, emit_success


@click.command(name="profile")
@click.option(
    "--from",
    "start_raw",
    type=str,
    help="Punto inicial en formato LAT,LON (ej. 37.0945,-3.3960).",
)
@click.option(
    "--to",
    "end_raw",
    type=str,
    help="Punto final en formato LAT,LON (ej. 37.0558,-3.3661).",
)
@click.option(
    "--distance",
    type=int,
    default=100,
    show_default=True,
    help="Paso de muestreo en metros (5..5000).",
)
@click.option(
    "--track",
    type=click.Path(path_type=Path, exists=True, dir_okay=False),
    help="GPX o LineString GeoJSON.",
)
@common_options
def profile_cmd(
    config: Config,
    start_raw: str | None,
    track: Path | None,
    end_raw: str | None,
    distance: int,
) -> None:
    """Calcula el perfil de una ruta GPX, GeoJSON o entre dos puntos LAT,LON.

    Ejemplo:

      ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100
    """
    if not (5 <= distance <= 5000):
        raise UsageError(
            f"--distance fuera de rango [5, 5000]: {distance}",
            hint="Usa un valor entre 5 y 5000 metros (recomendado 50-100).",
        )
    if config.crs not in ("EPSG:4326", "EPSG:4258", "CRS84"):
        raise UsageError(
            f"--from/--to solo admite CRS geográfico (grados LAT,LON), no {config.crs}.",
            hint="Usa --crs EPSG:4326 (por defecto).",
        )

    warnings: list[str] = []
    if track:
        if start_raw is not None or end_raw is not None or config.crs not in ("EPSG:4326", "CRS84"):
            raise UsageError("--track requiere WGS84 y excluye --from/--to.")
        samples, distances = sample(read_track(track), distance)
        if config.dry_run:
            url, payload = ProcessesAdapter.build_elevation_payload(samples[:100], crs=config.crs)
            emit_dry_run(
                "profile",
                method="POST",
                url=url,
                json_body=payload,
                source=PROCESSES_HOST,
                attribution=default_attribution(),
                config=config,
                extra=dict(total_points=len(samples), requests=(len(samples) + 99) // 100),
            )
            return
        with make_http_client(config) as client:
            heights, resp = ProcessesAdapter(client).get_elevation(samples, crs=config.crs)
        points = [
            ProfilePoint(d, h.lat, h.lon, h.elevation_m, h.status)
            for d, h in zip(distances, heights, strict=True)
        ]
        stats = ProcessesAdapter.profile_stats(points)
    else:
        if not start_raw or not end_raw:
            raise UsageError("Indica --from y --to, o --track.")
        start = parse_lat_lon_pair(start_raw)
        end = parse_lat_lon_pair(end_raw)

        warnings.extend(validate_lat_lon(*start))
        warnings.extend(validate_lat_lon(*end))

        if config.dry_run:
            url, payload = ProcessesAdapter.build_profile_payload(
                start, end, distance_m=distance, crs=config.crs
            )
            emit_dry_run(
                "profile",
                method="POST",
                url=url,
                json_body=payload,
                source=PROCESSES_HOST,
                attribution=default_attribution(),
                config=config,
            )
            return

        with make_http_client(config) as client:
            points, stats, resp = ProcessesAdapter(client).get_elevation_profile(
                start, end, distance_m=distance, crs=config.crs
            )

    if not points or all(p.status == "out_of_coverage" for p in points):
        raise NoDataError("El perfil no tiene cobertura de elevación en la zona indicada.")

    if not track and len(points) <= 2:
        warnings.append(
            "El servicio devolvió <=2 puntos (comportamiento habitual en tramos cortos <400 m)."
        )

    env = build_envelope(
        "profile",
        [p.to_dict() for p in points],
        source=PROCESSES_HOST,
        attribution=default_attribution(),
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs=config.crs,
        stats=stats,
        warnings=warnings or None,
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
