# SPDX-License-Identifier: MIT
"""Adapter for OGC API Processes on api-processes.idee.es."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from ign_cli.cache import TTL_ELEVATION
from ign_cli.errors import NoDataError, SchemaChangedError, UsageError
from ign_cli.geo import BBox, crs_epsg_code, multipoint_wkt, normalize_crs, point_wkt
from ign_cli.http import HttpClient, HttpResponse
from ign_cli.models import ElevationPoint, ElevationStats, ProfilePoint, TransformResult

PROCESSES_HOST = "api-processes.idee.es"
PROCESSES_BASE = f"https://{PROCESSES_HOST}/processes"
OUT_OF_COVERAGE_THRESHOLD = -9990.0
MAX_POINTS_PER_BATCH = 100


def _parse_number(val: Any, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise SchemaChangedError(
            f"Se esperaba un valor numérico para {label} en la respuesta del servicio.",
            detail=f"Recibido: {val!r}",
        )
    try:
        num = float(val)
    except OverflowError as exc:
        raise SchemaChangedError(f"Valor fuera de rango para {label}.") from exc
    if not math.isfinite(num):
        raise SchemaChangedError(
            f"Valor numérico no finito para {label} en la respuesta del servicio.",
            detail=f"Recibido: {val!r}",
        )
    return num


def _elevation_status(z: float) -> tuple[float | None, str]:
    if z <= OUT_OF_COVERAGE_THRESHOLD:
        return None, "out_of_coverage"
    return z, "ok"


class ProcessesAdapter:
    """Client adapter for api-processes.idee.es synchronous OGC processes."""

    def __init__(self, client: HttpClient) -> None:
        self.client = client

    @staticmethod
    def build_elevation_payload(
        points: Sequence[tuple[float, float]],
        *,
        crs: str = "EPSG:4326",
    ) -> tuple[str, dict[str, Any]]:
        """Build URL and JSON body for getElevation using mandatory WKT."""
        if not points:
            raise UsageError("Se requiere al menos un punto para consultar la elevación.")
        if len(points) == 1:
            lat, lon = points[0]
            geom = point_wkt(lon, lat)
        else:
            geom = multipoint_wkt([(lon, lat) for lat, lon in points])
        payload: dict[str, Any] = {
            "inputs": {
                "geom": geom,
                "formato": "wkt",
                "crs": crs_epsg_code(crs),
            }
        }
        return f"{PROCESSES_BASE}/getElevation/execution", payload

    def get_elevation(
        self,
        points: Sequence[tuple[float, float]],
        *,
        crs: str = "EPSG:4326",
    ) -> tuple[list[ElevationPoint], HttpResponse]:
        """Fetch elevation for one or more (lat, lon) points, batching at 100."""
        if not points:
            raise UsageError("Se requiere al menos un punto para consultar la elevación.")

        results: list[ElevationPoint] = []
        responses: list[HttpResponse] = []
        batches = [
            points[i : i + MAX_POINTS_PER_BATCH]
            for i in range(0, len(points), MAX_POINTS_PER_BATCH)
        ]

        for idx, batch in enumerate(batches):
            if idx > 0 and self.client.config.pause_s > 0:
                self.client._sleep(self.client.config.pause_s)
            url, payload = self.build_elevation_payload(batch, crs=crs)
            data, resp = self.client.post_json(url, json_body=payload, cache_ttl_s=TTL_ELEVATION)
            responses.append(resp)
            try:
                if not isinstance(data, dict) or not isinstance(data.get("values"), list):
                    raise SchemaChangedError(
                        "La respuesta de getElevation no contiene la lista 'values'.",
                        upstream={"http_status": resp.status_code, "url": resp.url},
                    )
                values = data["values"]
                if len(values) != len(batch):
                    raise SchemaChangedError(
                        "El número de elevaciones devueltas no coincide con los puntos enviados.",
                        detail=f"enviados={len(batch)}, recibidos={len(values)}",
                        upstream={"http_status": resp.status_code, "url": resp.url},
                    )
                for (in_lat, in_lon), item in zip(batch, values, strict=True):
                    if isinstance(item, list) and len(item) >= 3:
                        lon = _parse_number(item[0], "lon")
                        lat = _parse_number(item[1], "lat")
                        z = _parse_number(item[2], "elevation")
                    else:
                        lon, lat = in_lon, in_lat
                        z = _parse_number(item, "elevation")
                    elev, status = _elevation_status(z)
                    results.append(
                        ElevationPoint(
                            lat=lat,
                            lon=lon,
                            elevation_m=elev,
                            status="out_of_coverage" if status == "out_of_coverage" else "ok",
                        )
                    )
            except SchemaChangedError:
                self.client.invalidate_cache(resp)
                raise

        agg_resp = HttpResponse.aggregate(responses)
        return results, agg_resp

    @staticmethod
    def build_stats_payload(bbox: BBox) -> tuple[str, dict[str, Any]]:
        """Build URL and JSON body for simplifiedStatistics."""
        payload: dict[str, Any] = {
            "inputs": {
                "bbox": bbox.as_list(),
                "crs": crs_epsg_code(bbox.crs),
            }
        }
        return f"{PROCESSES_BASE}/simplifiedStatistics/execution", payload

    def get_elevation_stats(self, bbox: BBox) -> tuple[ElevationStats, HttpResponse]:
        """Fetch min/max/avg/std elevation statistics for a bounding box."""
        url, payload = self.build_stats_payload(bbox)
        data, resp = self.client.post_json(url, json_body=payload, cache_ttl_s=TTL_ELEVATION)
        try:
            if not isinstance(data, dict) or not isinstance(data.get("values"), dict):
                raise SchemaChangedError(
                    "La respuesta de simplifiedStatistics no contiene el objeto 'values'.",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )
            vals = data["values"]
            if "error" in vals:
                raise NoDataError(
                    "El bbox no tiene cobertura de elevación.",
                    detail=str(vals["error"]),
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )
            stats = ElevationStats(
                min_m=_parse_number(vals.get("min"), "values.min"),
                max_m=_parse_number(vals.get("max"), "values.max"),
                avg_m=_parse_number(vals.get("avg"), "values.avg"),
                std_m=_parse_number(vals.get("std"), "values.std"),
                bbox=bbox.as_list(),
            )
        except SchemaChangedError:
            self.client.invalidate_cache(resp)
            raise
        return stats, resp

    @staticmethod
    def build_profile_payload(
        start: tuple[float, float],
        end: tuple[float, float],
        *,
        distance_m: int = 100,
        crs: str = "EPSG:4326",
    ) -> tuple[str, dict[str, Any]]:
        """Build URL and JSON body for elevationProfile using MULTIPOINT WKT."""
        geom = multipoint_wkt([(start[1], start[0]), (end[1], end[0])])
        payload: dict[str, Any] = {
            "inputs": {
                "geom": geom,
                "formato": "wkt",
                "crs": crs_epsg_code(crs),
                "distance": distance_m,
                "withCoord": True,
                "withDistances": True,
            }
        }
        return f"{PROCESSES_BASE}/elevationProfile/execution", payload

    def get_elevation_profile(
        self,
        start: tuple[float, float],
        end: tuple[float, float],
        *,
        distance_m: int = 100,
        crs: str = "EPSG:4326",
    ) -> tuple[list[ProfilePoint], dict[str, Any], HttpResponse]:
        """Fetch elevation profile between two (lat, lon) points with strict distance checks."""
        url, payload = self.build_profile_payload(start, end, distance_m=distance_m, crs=crs)
        data, resp = self.client.post_json(url, json_body=payload, cache_ttl_s=TTL_ELEVATION)
        try:
            if not isinstance(data, dict) or not isinstance(data.get("values"), list):
                raise SchemaChangedError(
                    "La respuesta de elevationProfile no contiene la lista 'values'.",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )

            values = data["values"]
            if len(values) < 2:
                raise SchemaChangedError(
                    "La respuesta de elevationProfile debe incluir al menos 2 puntos.",
                    detail=f"puntos={len(values)}",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )

            sub_distances = data.get("distancias_sub")
            if not isinstance(sub_distances, list):
                raise SchemaChangedError(
                    "La respuesta de elevationProfile no incluye 'distancias_sub'.",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )
            if len(sub_distances) != len(values) - 1:
                raise SchemaChangedError(
                    "El número de distancias parciales no coincide con los tramos del perfil.",
                    detail=f"puntos={len(values)}, distancias_sub={len(sub_distances)}",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )

            parsed_steps = [
                _parse_number(step, f"distancias_sub[{i}]") for i, step in enumerate(sub_distances)
            ]
            for i, step in enumerate(parsed_steps):
                if step < 0:
                    raise SchemaChangedError(
                        f"Distancia parcial negativa en distancias_sub[{i}]: {step}",
                        upstream={"http_status": resp.status_code, "url": resp.url},
                    )

            points: list[ProfilePoint] = []
            cum_dist = 0.0
            prev_coord: tuple[float, float] | None = None
            for idx, item in enumerate(values):
                if not isinstance(item, list) or len(item) < 3:
                    raise SchemaChangedError(
                        "Cada elemento de 'values' en elevationProfile debe ser [lon, lat, z].",
                        detail=f"Recibido: {item!r}",
                        upstream={"http_status": resp.status_code, "url": resp.url},
                    )
                lon = _parse_number(item[0], "lon")
                lat = _parse_number(item[1], "lat")
                z = _parse_number(item[2], "elevation")

                if (
                    prev_coord is not None
                    and abs(lon - prev_coord[0]) < 1e-9
                    and abs(lat - prev_coord[1]) < 1e-9
                ):
                    continue

                if prev_coord is not None:
                    cum_dist += parsed_steps[idx - 1]

                prev_coord = (lon, lat)
                elev, status = _elevation_status(z)
                points.append(
                    ProfilePoint(
                        dist_m=cum_dist,
                        lat=lat,
                        lon=lon,
                        elevation_m=elev,
                        status="out_of_coverage" if status == "out_of_coverage" else "ok",
                    )
                )
        except SchemaChangedError:
            self.client.invalidate_cache(resp)
            raise

        return points, self.profile_stats(points), resp

    @staticmethod
    def profile_stats(points: list[ProfilePoint]) -> dict[str, Any]:
        slopes = []
        valid_elevs = [p.elevation_m for p in points if p.elevation_m is not None]
        gain = 0.0
        loss = 0.0
        for prev_pt, curr_pt in zip(points, points[1:], strict=False):
            if prev_pt.elevation_m is None or curr_pt.elevation_m is None:
                continue
            diff = curr_pt.elevation_m - prev_pt.elevation_m
            step = curr_pt.dist_m - prev_pt.dist_m
            if step > 0:
                slopes.append(abs(diff) * 100 / step)
            if diff > 0:
                gain += diff
            else:
                loss += -diff

        stats: dict[str, Any] = {
            "points": len(points),
            "total_distance_m": round(points[-1].dist_m, 2) if points else 0,
            "min_elevation_m": round(min(valid_elevs), 2) if valid_elevs else None,
            "max_elevation_m": round(max(valid_elevs), 2) if valid_elevs else None,
            "elevation_gain_m": round(gain, 2),
            "elevation_loss_m": round(loss, 2),
        }
        stats.update(
            coverage_pct=round(100 * len(valid_elevs) / len(points), 2) if points else 0,
            mean_elevation_m=round(sum(valid_elevs) / len(valid_elevs), 2) if valid_elevs else None,
            max_abs_slope_pct=round(max(slopes), 2) if slopes else None,
        )
        return stats

    @staticmethod
    def build_transform_payload(
        x: float,
        y: float,
        *,
        from_crs: str,
        to_crs: str,
    ) -> tuple[str, dict[str, Any]]:
        """Build URL and JSON body for coordinatesTransform (flat [x, y] array)."""
        if not (math.isfinite(x) and math.isfinite(y)):
            raise UsageError(f"Coordenadas no finitas para transformación: ({x!r}, {y!r})")
        payload: dict[str, Any] = {
            "inputs": {
                "points": [x, y],
                "source": crs_epsg_code(from_crs),
                "target": crs_epsg_code(to_crs),
            }
        }
        return f"{PROCESSES_BASE}/coordinatesTransform/execution", payload

    def transform_point(
        self,
        x: float,
        y: float,
        *,
        from_crs: str,
        to_crs: str,
    ) -> tuple[TransformResult, HttpResponse]:
        """Transform a single coordinate pair (x, y) between CRS."""
        norm_from = normalize_crs(from_crs)
        norm_to = normalize_crs(to_crs)
        url, payload = self.build_transform_payload(x, y, from_crs=norm_from, to_crs=norm_to)
        data, resp = self.client.post_json(url, json_body=payload, cache_ttl_s=TTL_ELEVATION)
        try:
            if not isinstance(data, dict) or "x" not in data or "y" not in data:
                raise SchemaChangedError(
                    "La respuesta de coordinatesTransform no contiene 'x' e 'y'.",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )
            out_x = _parse_number(data["x"], "x")
            out_y = _parse_number(data["y"], "y")
        except SchemaChangedError:
            self.client.invalidate_cache(resp)
            raise
        return TransformResult(x=out_x, y=out_y, from_crs=norm_from, to_crs=norm_to), resp
