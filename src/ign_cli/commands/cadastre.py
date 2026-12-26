# SPDX-License-Identifier: MIT
"""CLI for public cadastral parcels and building footprints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click

from ign_cli.adapters.cadastre import CREDIT, HOST, fetch, parcel_reference, request
from ign_cli.adapters.timeline import around
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.commands.catalog import GEOCODER, resolved_address
from ign_cli.config import Config
from ign_cli.errors import UsageError
from ign_cli.geo import parse_bbox, validate_lat_lon
from ign_cli.geo.tracks import meters
from ign_cli.http import HttpResponse
from ign_cli.output import build_envelope, emit_success, write_atomic_bytes


def run(
    config: Config,
    buildings: bool,
    *,
    ref: str | None,
    lat: float | None,
    lon: float | None,
    geometry: bool,
    out: Path | None,
    force: bool,
    bbox: str | None = None,
    place: str | None = None,
    radius: int | None = None,
    limit: int = 100,
) -> None:
    command = "buildings" if buildings else "parcel"
    if config.crs not in ("EPSG:4326", "CRS84"):
        raise UsageError("Indica coordenadas WGS84 en grados.")
    if sum(
        (ref is not None, lat is not None or lon is not None, bbox is not None, place is not None)
    ) != 1 or (lat is None) != (lon is None):
        raise UsageError("Elige un único modo de consulta y usa juntas --lat y --lon.")
    if radius is not None and (ref is not None or bbox is not None):
        raise UsageError("--radius requiere un centro o un lugar.")
    if force and not out or (out and out.exists() and not force and not config.dry_run):
        raise UsageError("Usa --out y añade --force para sobrescribir el fichero.")
    credit = CREDIT
    warnings = []
    operations = []
    if ref is not None:
        if len(ref.strip()) == 20:
            warnings.append("Se usan los primeros 14 caracteres para identificar la parcela.")
        ref = parcel_reference(ref)
    area = parse_bbox(bbox) if bbox is not None else None
    if area:
        sw = (area.min_y, area.min_x)
        if (
            meters(sw, (area.max_y, area.min_x)) * meters(sw, (area.min_y, area.max_x)) > 4_000_000
            or not area.is_within_spain()
        ):
            raise UsageError("Usa un recorte de España de hasta 4 km².")
    if place is not None:
        if not place.strip():
            raise UsageError("Lugar vacío.")
        credit += " / CartoCiudad CC-BY 4.0 scne.es"
        find_url = GEOCODER + "find"
        query = {"q": place.strip()}
        if config.dry_run:
            emit_dry_run(
                command,
                method="GET",
                url=find_url,
                params=query,
                source=HOST,
                attribution=credit,
                config=config,
                extra=dict(radius_m=radius or 100, next_url=f"https://{HOST}/INSPIRE/wfsBU.aspx"),
            )
            return
        with make_http_client(config) as client:
            raw, operation = client.get_json(find_url, params=query)
            operations.append(operation)
            center = resolved_address(raw)
            lat, lon = center["lat"], center["lon"]
    point = None
    if lat is not None and lon is not None:
        validate_lat_lon(lat, lon)
        area = around(lat, lon, (radius or 100) if buildings else 2)
        if not buildings:
            point = lon, lat
    if config.dry_run:
        url, params = request(buildings, ref, area)
        emit_dry_run(
            command,
            method="GET",
            url=url,
            params=params,
            config=config,
            source=HOST,
            attribution=credit,
            extra={"limit": limit} if buildings else None,
        )
        return
    with make_http_client(config) as client:
        rows, resp = fetch(client, buildings, ref, area, point)
    response = HttpResponse.aggregate([*operations, resp])
    total = len(rows)
    if buildings and total > limit:
        rows = rows[:limit]
        warnings.append("Resultados limitados localmente por --limit.")
    if any(row.get("point_relation") == "boundary" for row in rows):
        warnings.append("Punto sobre un borde. Puede corresponder a varias parcelas.")
    stats: dict[str, Any] = dict(matched=total, returned=len(rows))
    if out:
        collection = dict(
            type="FeatureCollection",
            attribution=credit,
            features=[
                dict(
                    type="Feature",
                    geometry=row["geometry"],
                    properties={k: v for k, v in row.items() if k != "geometry"},
                )
                for row in rows
            ],
        )
        content = json.dumps(
            collection, allow_nan=False, ensure_ascii=False, separators=(",", ":")
        ).encode()
        stats.update(file=str(out), bytes=write_atomic_bytes(out, content, force=force))
    if not geometry and not out:
        for row in rows:
            del row["geometry"]
    emit_success(
        build_envelope(
            command,
            rows,
            source=HOST,
            attribution=credit,
            crs="EPSG:4326",
            stats=stats,
            warnings=warnings,
            elapsed_ms=response.elapsed_ms,
            retrieved_at=response.retrieved_at or None,
            request=response.provenance_dict() if config.provenance else None,
        ),
        config.format,
    )


@click.command("parcel")
@click.option("--ref", help="Referencia catastral de 14 o 20 caracteres.")
@click.option("--lat", type=float)
@click.option("--lon", type=float)
@click.option("--geometry", is_flag=True, help="Incluye el polígono GeoJSON.")
@click.option("--out", type=click.Path(path_type=Path, dir_okay=False), help="Guarda GeoJSON.")
@click.option("--force", is_flag=True)
@common_options
def parcel_cmd(config: Config, **kwargs: Any) -> None:
    """Busca la parcela catastral por referencia o punto WGS84."""
    run(config, False, **kwargs)


@click.command("buildings")
@click.option("--ref", help="Referencia de una parcela.")
@click.option("--bbox", help="Rectángulo WGS84, máximo 4 km².")
@click.option("--place", help="Localiza el centro con CartoCiudad.")
@click.option("--lat", type=float)
@click.option("--lon", type=float)
@click.option(
    "--radius", type=click.IntRange(1, 1000), help="Metros del centro al borde. Por defecto 100."
)
@click.option(
    "--limit",
    type=click.IntRange(1, 5000),
    default=100,
    show_default=True,
    help="Máximo local de edificios.",
)
@click.option("--geometry", is_flag=True)
@click.option("--out", type=click.Path(path_type=Path, dir_okay=False), help="Guarda GeoJSON.")
@click.option("--force", is_flag=True)
@common_options
def buildings_cmd(config: Config, **kwargs: Any) -> None:
    """Consulta huellas de edificios INSPIRE por parcela, centro o área."""
    run(config, True, **kwargs)
