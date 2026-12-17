# SPDX-License-Identifier: MIT
"""CLI command: ign elevation."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import click

from ign_cli.adapters.processes import PROCESSES_HOST, ProcessesAdapter
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.geo import parse_bbox, validate_lat_lon
from ign_cli.output import build_envelope, emit_success


def _load_geojson_points(path: Path) -> list[tuple[float, float]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UsageError(
            f"No se pudo leer el fichero GeoJSON de puntos: {path}",
            detail=str(exc),
        ) from exc

    if not isinstance(data, dict):
        raise UsageError("El fichero GeoJSON debe ser un objeto JSON válido.")

    def _extract_point(geom: Any) -> tuple[float, float]:
        if not isinstance(geom, dict) or geom.get("type") != "Point":
            raise UsageError("Solo se admiten geometrías GeoJSON de tipo 'Point'.")
        coords = geom.get("coordinates")
        if not isinstance(coords, list) or len(coords) < 2:
            raise UsageError("Coordenadas GeoJSON inválidas en geometría Point.")
        raw_lon, raw_lat = coords[0], coords[1]
        if isinstance(raw_lon, bool) or isinstance(raw_lat, bool):
            raise UsageError("Coordenadas GeoJSON booleanas no válidas en geometría Point.")
        try:
            lon = float(raw_lon)
            lat = float(raw_lat)
        except (TypeError, ValueError) as exc:
            raise UsageError(
                "Coordenadas GeoJSON no numéricas en geometría Point.",
                detail=f"coordinates={coords[:2]!r}",
            ) from exc
        if not (math.isfinite(lon) and math.isfinite(lat)):
            raise UsageError("Coordenadas GeoJSON no finitas en geometría Point.")
        return lat, lon

    gtype = data.get("type")
    if gtype == "Point":
        return [_extract_point(data)]
    if gtype == "Feature":
        return [_extract_point(data.get("geometry"))]
    if gtype == "FeatureCollection":
        features = data.get("features")
        if not isinstance(features, list) or not features:
            raise UsageError("La FeatureCollection no contiene features.")
        return [
            _extract_point(f.get("geometry") if isinstance(f, dict) else None)
            for f in features
        ]

    raise UsageError(
        f"Tipo GeoJSON no soportado en --points: {gtype!r}",
        hint="Usa FeatureCollection de Point, Feature o Point.",
    )


@click.command(name="elevation")
@click.option("--lat", type=float, default=None, help="Latitud en grados (ej. 36.84).")
@click.option("--lon", type=float, default=None, help="Longitud en grados (ej. -2.46).")
@click.option(
    "--points",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=None,
    help="Fichero GeoJSON (FeatureCollection de puntos).",
)
@click.option(
    "--bbox",
    type=str,
    default=None,
    help="BBox minlon,minlat,maxlon,maxlat (requiere --stats).",
)
@click.option(
    "--stats",
    is_flag=True,
    default=False,
    help="Calcula estadísticas min/max/avg/std sobre --bbox.",
)
@common_options
def elevation_cmd(
    config: Config,
    lat: float | None,
    lon: float | None,
    points: Path | None,
    bbox: str | None,
    stats: bool,
) -> None:
    """Consulta la altitud (MDT) de uno o varios puntos o estadísticas de un bbox.

    Ejemplos:

      ign elevation --lat 36.84 --lon -2.46

      ign elevation --bbox -2.50,36.80,-2.42,36.88 --stats
    """
    has_latlon = lat is not None or lon is not None
    has_points = points is not None
    has_bbox = bbox is not None

    modes = int(has_latlon) + int(has_points) + int(has_bbox)
    if modes != 1:
        raise UsageError(
            "Indica exactamente un modo: (--lat y --lon), --points o (--bbox --stats).",
            hint="Ejemplo: ign elevation --lat 36.84 --lon -2.46",
        )

    if has_latlon:
        if lat is None or lon is None:
            raise UsageError("Debes indicar tanto --lat como --lon.")
        if stats:
            raise UsageError("--stats solo puede usarse junto con --bbox.")
        if config.crs not in ("EPSG:4326", "EPSG:4258", "CRS84"):
            raise UsageError(
                f"--lat/--lon solo admite CRS geográfico (grados), no {config.crs}.",
                hint="Usa --crs EPSG:4326 (por defecto) o convierte antes con 'ign transform'.",
            )
        warnings = validate_lat_lon(lat, lon)
        coords = [(lat, lon)]
        if config.dry_run:
            url, payload = ProcessesAdapter.build_elevation_payload(coords, crs=config.crs)
            emit_dry_run(
                "elevation",
                method="POST",
                url=url,
                json_body=payload,
                source=PROCESSES_HOST,
                attribution=default_attribution(),
                config=config,
            )
            return
        with make_http_client(config) as client:
            results, resp = ProcessesAdapter(client).get_elevation(coords, crs=config.crs)
        if all(r.status == "out_of_coverage" for r in results):
            raise NoDataError(
                "La coordenada está fuera de cobertura del modelo de elevaciones.",
                detail=f"lat={lat}, lon={lon}",
            )
        env = build_envelope(
            "elevation",
            [r.to_dict() for r in results],
            source=PROCESSES_HOST,
            attribution=default_attribution(),
            elapsed_ms=resp.elapsed_ms,
            cached=resp.cached,
            retrieved_at=resp.retrieved_at or None,
            crs=config.crs,
            warnings=warnings or None,
            request=resp.provenance_dict() if config.provenance else None,
        )
        emit_success(env, config.format)
        return

    if has_points:
        assert points is not None
        if stats:
            raise UsageError("--stats solo puede usarse junto con --bbox.")
        if config.crs not in ("EPSG:4326", "EPSG:4258", "CRS84"):
            raise UsageError(
                f"--points (GeoJSON) solo admite CRS geográfico (grados), no {config.crs}.",
                hint="Usa --crs EPSG:4326 (por defecto).",
            )
        coords = _load_geojson_points(points)
        warnings_list: list[str] = []
        for p_lat, p_lon in coords:
            warnings_list.extend(validate_lat_lon(p_lat, p_lon))
        if config.dry_run:
            url, payload = ProcessesAdapter.build_elevation_payload(coords[:100], crs=config.crs)
            emit_dry_run(
                "elevation",
                method="POST",
                url=url,
                json_body=payload,
                source=PROCESSES_HOST,
                attribution=default_attribution(),
                config=config,
                extra={"total_points": len(coords)},
            )
            return
        with make_http_client(config) as client:
            results, resp = ProcessesAdapter(client).get_elevation(coords, crs=config.crs)
        if all(r.status == "out_of_coverage" for r in results):
            raise NoDataError("Todos los puntos están fuera de cobertura del servicio.")
        env = build_envelope(
            "elevation",
            [r.to_dict() for r in results],
            source=PROCESSES_HOST,
            attribution=default_attribution(),
            elapsed_ms=resp.elapsed_ms,
            cached=resp.cached,
            retrieved_at=resp.retrieved_at or None,
            crs=config.crs,
            warnings=warnings_list or None,
            request=resp.provenance_dict() if config.provenance else None,
        )
        emit_success(env, config.format)
        return

    # --bbox + --stats
    assert bbox is not None
    if not stats:
        raise UsageError(
            "El uso de --bbox en elevation requiere el flag --stats.",
            hint="Usa: ign elevation --bbox minlon,minlat,maxlon,maxlat --stats",
        )
    parsed_bbox = parse_bbox(bbox, crs=config.crs)
    bbox_warnings: list[str] = []
    if not parsed_bbox.is_within_spain():
        bbox_warnings.append("El bbox indicado está fuera del ámbito habitual de España.")
    if config.dry_run:
        url, payload = ProcessesAdapter.build_stats_payload(parsed_bbox)
        emit_dry_run(
            "elevation",
            method="POST",
            url=url,
            json_body=payload,
            source=PROCESSES_HOST,
            attribution=default_attribution(),
            config=config,
        )
        return
    with make_http_client(config) as client:
        stats_obj, resp = ProcessesAdapter(client).get_elevation_stats(parsed_bbox)
    env = build_envelope(
        "elevation",
        [stats_obj.to_dict()],
        source=PROCESSES_HOST,
        attribution=default_attribution(),
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs=parsed_bbox.crs,
        warnings=bbox_warnings or None,
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
