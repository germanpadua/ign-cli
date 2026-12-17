# SPDX-License-Identifier: MIT
"""CLI command: ign bounds."""

from __future__ import annotations

import json
from pathlib import Path

import click

from ign_cli.adapters.features import FEATURES_IGN_HOST, FeaturesAdapter
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.geo import parse_bbox
from ign_cli.output import build_envelope, emit_success, write_atomic_bytes


@click.command(name="bounds")
@click.option("--name", type=str, default=None, help="Nombre exacto de la unidad administrativa.")
@click.option(
    "--bbox",
    type=str,
    default=None,
    help="Filtro espacial minlon,minlat,maxlon,maxlat.",
)
@click.option(
    "--level",
    type=click.Choice(
        ["auto", "municipio", "provincia", "comunidad", "pais"],
        case_sensitive=False,
    ),
    default="auto",
    show_default=True,
    help="Nivel administrativo para filtrar coincidencias.",
)
@click.option(
    "--geometry",
    is_flag=True,
    default=False,
    help="Incluye la geometría completa (por defecto usa skipGeometry=true).",
)
@click.option(
    "--max-features",
    type=int,
    default=20,
    show_default=True,
    help="Máximo de unidades a devolver (1..200).",
)
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Guarda los resultados como GeoJSON FeatureCollection (implica --geometry).",
)
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help="Sobrescribe --out si ya existe.",
)
@common_options
def bounds_cmd(
    config: Config,
    name: str | None,
    bbox: str | None,
    level: str,
    geometry: bool,
    max_features: int,
    out: Path | None,
    force: bool,
) -> None:
    """Consulta límites administrativos oficiales (municipios, provincias, CCAA).

    Ejemplos:

      ign bounds --name "Almería" --level municipio

      ign bounds --name "Almería" --level provincia --geometry --out almeria.geojson
    """
    if name is not None:
        name = name.strip()
        if not name:
            raise UsageError("El parámetro --name no puede estar vacío.")
    if name is None and bbox is None:
        raise UsageError(
            "Debes indicar --name o --bbox.",
            hint="Ejemplo: ign bounds --name Almería --level municipio",
        )
    if not (1 <= max_features <= 200):
        raise UsageError("--max-features debe estar entre 1 y 200.")

    if config.crs not in ("EPSG:4326", "EPSG:4258", "CRS84"):
        raise UsageError(
            f"bounds solo admite CRS geográfico (EPSG:4326/CRS84), no {config.crs}.",
            hint="Usa --crs EPSG:4326 o convierte el bbox con 'ign transform'.",
        )

    parsed_bbox = parse_bbox(bbox, crs=config.crs) if bbox is not None else None
    include_geometry = geometry or (out is not None)

    if config.dry_run:
        url, params = FeaturesAdapter.build_admin_units_request(
            name=name,
            bbox=parsed_bbox,
            include_geometry=include_geometry,
            max_features=max_features,
        )
        emit_dry_run(
            "bounds",
            method="GET",
            url=url,
            params=params,
            source=FEATURES_IGN_HOST,
            attribution=default_attribution(),
            config=config,
        )
        return

    if out is not None and out.exists() and not force:
        raise UsageError(
            f"El fichero de salida ya existe: {out}",
            hint="Usa --force para sobrescribir.",
        )

    with make_http_client(config) as client:
        units, resp = FeaturesAdapter(client).get_admin_units(
            name=name,
            bbox=parsed_bbox,
            level=level,
            include_geometry=include_geometry,
            max_features=max_features,
        )

    if not units:
        raise NoDataError(
            "No se encontraron unidades administrativas con los filtros indicados.",
            hint="Comprueba la ortografía exacta en --name (tildes incluidas) o usa --level auto.",
        )

    if out is not None:
        fc = {
            "type": "FeatureCollection",
            "features": [u.to_geojson_feature() for u in units],
        }
        payload_bytes = json.dumps(fc, ensure_ascii=False, allow_nan=False).encode("utf-8")
        written = write_atomic_bytes(out, payload_bytes, force=force)
        results = [{"file": str(out), "bytes": written, "features": len(units)}]
    else:
        results = [u.to_dict() for u in units]

    env = build_envelope(
        "bounds",
        results,
        source=FEATURES_IGN_HOST,
        attribution=default_attribution(),
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs="EPSG:4326",
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
