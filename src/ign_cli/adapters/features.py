# SPDX-License-Identifier: MIT
"""Adapter for OGC API Features on api-features.ign.es."""

from __future__ import annotations

import math
import unicodedata
from dataclasses import replace
from typing import Any

from ign_cli.cache import TTL_FEATURES
from ign_cli.errors import SchemaChangedError, UsageError
from ign_cli.geo import BBox
from ign_cli.http import HttpClient, HttpResponse
from ign_cli.models import AdminUnit, ToponymResult

FEATURES_IGN_HOST = "api-features.ign.es"
FEATURES_IGN_BASE = f"https://{FEATURES_IGN_HOST}"
ADMIN_UNIT_URL = f"{FEATURES_IGN_BASE}/collections/administrativeunit/items"
NAMED_PLACE_URL = f"{FEATURES_IGN_BASE}/collections/namedplace/items"


def _strip_accents_lower(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return " ".join(ascii_only.lower().split())


def _normalize_level(raw: str) -> str:
    norm = _strip_accents_lower(raw)
    if norm in ("comunidad", "comunidad autonoma", "ciudad autonoma"):
        return "comunidad"
    if norm in ("municipio", "provincia", "pais", "auto"):
        return norm
    return norm


def _optional_str(val: Any) -> str | None:
    if val is None:
        return None
    text = str(val).strip()
    return text if text else None


def _geometry_bbox(geom: dict[str, Any]) -> list[float] | None:
    coords = geom.get("coordinates")
    if not isinstance(coords, list) or not coords:
        return None
    xs: list[float] = []
    ys: list[float] = []

    def _walk(node: Any) -> None:
        if isinstance(node, list) and node:
            if isinstance(node[0], (int, float)) and len(node) >= 2:
                xs.append(float(node[0]))
                ys.append(float(node[1]))
            else:
                for child in node:
                    _walk(child)

    _walk(coords)
    if not xs or not ys:
        return None
    return [round(min(xs), 6), round(min(ys), 6), round(max(xs), 6), round(max(ys), 6)]


class FeaturesAdapter:
    """Client adapter for api-features.ign.es (pygeoapi 0.20.0)."""

    def __init__(self, client: HttpClient) -> None:
        self.client = client

    @staticmethod
    def build_admin_units_request(
        *,
        name: str | None = None,
        bbox: BBox | None = None,
        include_geometry: bool = False,
        max_features: int = 20,
    ) -> tuple[str, dict[str, Any]]:
        """Build URL and query params for administrativeunit items."""
        if name is None and bbox is None:
            raise UsageError(
                "Indica --name o --bbox para consultar límites administrativos.",
                hint="Ejemplo: ign bounds --name Almería --level municipio",
            )
        page_limit = max(1, min(max_features, 5 if include_geometry else 50))
        params: dict[str, Any] = {
            "f": "json",
            "limit": page_limit,
        }
        if not include_geometry:
            params["skipGeometry"] = "true"
        if name is not None:
            params["nameunit"] = name
        if bbox is not None:
            params["bbox"] = bbox.to_ogc_param()
        return ADMIN_UNIT_URL, params

    @staticmethod
    def _parse_admin_feature(feat: Any, *, include_geometry: bool) -> AdminUnit:
        if not isinstance(feat, dict):
            raise SchemaChangedError("Feature inválida en la respuesta de api-features.")
        props = feat.get("properties")
        if not isinstance(props, dict):
            raise SchemaChangedError("Feature sin objeto 'properties' en api-features.")

        raw_bbox = feat.get("bbox")
        bbox_list: list[float] | None = None
        if isinstance(raw_bbox, list) and len(raw_bbox) >= 4:
            try:
                parsed_bbox = [float(x) for x in raw_bbox[:4]]
            except (TypeError, ValueError) as exc:
                raise SchemaChangedError(
                    "Campo 'bbox' no numérico en la respuesta de api-features.",
                    detail=str(exc),
                ) from exc
            if not all(math.isfinite(x) for x in parsed_bbox):
                raise SchemaChangedError("Campo 'bbox' con valores no finitos en api-features.")
            bbox_list = parsed_bbox

        raw_geom = feat.get("geometry")
        geometry = raw_geom if (include_geometry and isinstance(raw_geom, dict)) else None
        if bbox_list is None and geometry is not None:
            bbox_list = _geometry_bbox(geometry)

        return AdminUnit(
            id=str(feat.get("id", "")),
            name=str(props.get("nameunit") or ""),
            level=str(props.get("nationallevelname") or ""),
            national_code=_optional_str(props.get("nationalcode")),
            country=_optional_str(props.get("country")),
            codnut1=_optional_str(props.get("codnut1")),
            codnut2=_optional_str(props.get("codnut2")),
            codnut3=_optional_str(props.get("codnut3")),
            bbox=bbox_list,
            geometry=geometry,
        )

    @staticmethod
    def _next_link(data: dict[str, Any]) -> str | None:
        links = data.get("links")
        if not isinstance(links, list):
            return None
        for link in links:
            if isinstance(link, dict) and link.get("rel") == "next":
                href = link.get("href")
                if isinstance(href, str) and href:
                    return href
        return None

    def get_admin_units(
        self,
        *,
        name: str | None = None,
        bbox: BBox | None = None,
        level: str = "auto",
        include_geometry: bool = False,
        max_features: int = 20,
    ) -> tuple[list[AdminUnit], HttpResponse]:
        """Query administrativeunit with skipGeometry=true by default and bounded pagination."""
        if max_features < 1:
            raise UsageError("--max-features debe ser al menos 1.")
        url, params = self.build_admin_units_request(
            name=name,
            bbox=bbox,
            include_geometry=include_geometry,
            max_features=max_features,
        )
        target_level = _normalize_level(level)
        max_bytes = (
            self.client.config.max_binary_bytes
            if include_geometry
            else self.client.config.max_json_bytes
        )

        units: list[AdminUnit] = []
        responses: list[HttpResponse] = []
        next_url: str | None = url
        next_params: dict[str, Any] | None = params
        seen_urls: set[str] = set()
        page = 0

        while next_url is not None and len(units) < max_features:
            if page > 0:
                if next_url in seen_urls:
                    break
                if self.client.config.pause_s > 0:
                    self.client._sleep(self.client.config.pause_s)
            seen_urls.add(next_url)
            data, resp = self.client.get_json(
                next_url,
                params=next_params,
                cache_ttl_s=TTL_FEATURES,
                max_bytes=max_bytes,
            )
            responses.append(resp)
            if not isinstance(data, dict) or not isinstance(data.get("features"), list):
                raise SchemaChangedError(
                    "La respuesta de api-features no es una FeatureCollection válida.",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )
            features = data["features"]
            for feat in features:
                unit = self._parse_admin_feature(feat, include_geometry=include_geometry)
                if target_level != "auto" and _normalize_level(unit.level) != target_level:
                    continue
                units.append(unit)
                if len(units) >= max_features:
                    break

            if not features:
                break
            next_url = self._next_link(data)
            next_params = None
            page += 1

        total_elapsed = sum(r.elapsed_ms for r in responses)
        all_cached = all(r.cached for r in responses)
        agg_resp = replace(responses[-1], elapsed_ms=total_elapsed, cached=all_cached)
        return units, agg_resp

    @staticmethod
    def build_namedplace_request(
        *,
        query: str | None = None,
        bbox: BBox | None = None,
        limit: int = 10,
    ) -> tuple[str, dict[str, Any]]:
        """Build URL and query params for namedplace using etiqueta= (never q=)."""
        cleaned = query.strip() if query is not None else None
        if not cleaned and bbox is None:
            raise UsageError(
                "Indica un texto de búsqueda o --bbox.",
                hint='Ejemplo: ign search "Sierra Nevada" --limit 5',
            )
        clamped_limit = max(1, min(limit, 50))
        params: dict[str, Any] = {
            "f": "json",
            "limit": clamped_limit,
        }
        if cleaned:
            params["etiqueta"] = cleaned
        if bbox is not None:
            params["bbox"] = bbox.to_ogc_param()
        return NAMED_PLACE_URL, params

    @staticmethod
    def _parse_toponym_feature(feat: Any) -> ToponymResult:
        if not isinstance(feat, dict):
            raise SchemaChangedError("Feature inválida en la respuesta de namedplace.")
        props = feat.get("properties")
        if not isinstance(props, dict):
            raise SchemaChangedError("Feature sin objeto 'properties' en namedplace.")

        lon: float | None = None
        lat: float | None = None
        geom = feat.get("geometry")
        if isinstance(geom, dict) and geom.get("type") == "Point":
            coords = geom.get("coordinates")
            if isinstance(coords, list) and len(coords) >= 2:
                try:
                    raw_lon = float(coords[0])
                    raw_lat = float(coords[1])
                except (TypeError, ValueError) as exc:
                    raise SchemaChangedError("Coordenadas inválidas en namedplace.") from exc
                if math.isfinite(raw_lon) and math.isfinite(raw_lat):
                    lon = raw_lon
                    lat = raw_lat

        return ToponymResult(
            id=str(feat.get("id", "")),
            label=str(props.get("etiqueta") or ""),
            kind=_optional_str(props.get("tipo")),
            ngbe_code=_optional_str(props.get("codigo_ngbe")),
            lon=lon,
            lat=lat,
            source_dataset=_optional_str(props.get("fuente")),
            date=_optional_str(props.get("fecha")),
        )

    def search_toponyms(
        self,
        *,
        query: str | None = None,
        bbox: BBox | None = None,
        limit: int = 10,
    ) -> tuple[list[ToponymResult], HttpResponse]:
        """Search NGBE toponyms via namedplace (exact etiqueta= and/or bbox=)."""
        url, params = self.build_namedplace_request(query=query, bbox=bbox, limit=limit)
        data, resp = self.client.get_json(url, params=params, cache_ttl_s=TTL_FEATURES)
        if not isinstance(data, dict) or not isinstance(data.get("features"), list):
            raise SchemaChangedError(
                "La respuesta de namedplace no es una FeatureCollection válida.",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )
        results = [self._parse_toponym_feature(feat) for feat in data["features"]]
        return results, resp
