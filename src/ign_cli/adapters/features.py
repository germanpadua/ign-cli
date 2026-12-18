# SPDX-License-Identifier: MIT
"""Adapter for OGC API Features on api-features.ign.es."""

from __future__ import annotations

import math
import unicodedata
from dataclasses import replace
from typing import Any
from urllib.parse import urljoin, urlparse

from ign_cli.cache import TTL_FEATURES
from ign_cli.errors import SchemaChangedError, UpstreamError, UsageError
from ign_cli.geo import BBox
from ign_cli.http import HttpClient, HttpResponse
from ign_cli.models import AdminUnit, ToponymResult

FEATURES_IGN_HOST = "api-features.ign.es"
FEATURES_IGN_BASE = f"https://{FEATURES_IGN_HOST}"
ADMIN_UNIT_URL = f"{FEATURES_IGN_BASE}/collections/administrativeunit/items"
NAMED_PLACE_URL = f"{FEATURES_IGN_BASE}/collections/namedplace/items"
MAX_PAGINATION_PAGES = 20
_MAX_GEOMETRY_VERTICES = 500_000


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


def _require_non_empty_str(val: Any, field_name: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise SchemaChangedError(
            f"Campo obligatorio ausente o vacío en api-features: {field_name}.",
            detail=f"Valor recibido: {val!r}",
        )
    return val.strip()


def _parse_lon_lat(coords: Any, label: str) -> tuple[float, float]:
    if not isinstance(coords, list) or len(coords) < 2:
        raise SchemaChangedError(f"Coordenada inválida en {label}.")
    raw_lon, raw_lat = coords[0], coords[1]
    if (
        isinstance(raw_lon, bool)
        or isinstance(raw_lat, bool)
        or not isinstance(raw_lon, (int, float))
        or not isinstance(raw_lat, (int, float))
    ):
        raise SchemaChangedError(f"Coordenada no numérica en {label}: {coords[:2]!r}")
    try:
        lon = float(raw_lon)
        lat = float(raw_lat)
    except OverflowError as exc:
        raise SchemaChangedError(
            f"Coordenada fuera de rango numérico en {label}: {coords[:2]!r}"
        ) from exc
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise SchemaChangedError(f"Coordenada no finita en {label}: {coords[:2]!r}")
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise SchemaChangedError(f"Coordenada fuera de rango geográfico en {label}: ({lon}, {lat})")
    return lon, lat


def _parse_position(coords: Any, label: str) -> tuple[float | int, ...]:
    lon, lat = _parse_lon_lat(coords, label)
    extras: list[float | int] = []
    for raw_extra in coords[2:]:
        if isinstance(raw_extra, bool) or not isinstance(raw_extra, (int, float)):
            raise SchemaChangedError(f"Coordenada adicional no numérica en {label}: {coords!r}")
        try:
            val = float(raw_extra)
        except OverflowError as exc:
            raise SchemaChangedError(
                f"Coordenada adicional fuera de rango numérico en {label}: {coords!r}"
            ) from exc
        if not math.isfinite(val):
            raise SchemaChangedError(f"Coordenada adicional no finita en {label}: {coords!r}")
        extras.append(raw_extra)
    return (lon, lat, *extras)


def _validate_polygon_rings(geom: dict[str, Any]) -> list[float]:
    """Validate Polygon/MultiPolygon GeoJSON structure and return [minx, miny, maxx, maxy]."""
    gtype = geom.get("type")
    coords = geom.get("coordinates")
    if gtype not in ("Polygon", "MultiPolygon") or not isinstance(coords, list) or not coords:
        raise SchemaChangedError(
            "Geometría administrativa incompatible (se esperaba Polygon o MultiPolygon).",
            detail=f"type={gtype!r}",
        )

    polygons = [coords] if gtype == "Polygon" else coords
    if len(polygons) > 10_000:
        raise SchemaChangedError("Demasiados polígonos en geometría de api-features.")

    xs: list[float] = []
    ys: list[float] = []
    vertices = 0
    for poly in polygons:
        if not isinstance(poly, list) or not poly:
            raise SchemaChangedError("Polígono vacío o malformado en api-features.")
        for ring in poly:
            if not isinstance(ring, list) or len(ring) < 4:
                raise SchemaChangedError("Anillo de polígono con menos de 4 vértices.")
            first_pos: tuple[float | int, ...] | None = None
            last_pos: tuple[float | int, ...] | None = None
            for pt in ring:
                vertices += 1
                if vertices > _MAX_GEOMETRY_VERTICES:
                    raise SchemaChangedError("Geometría supera el límite máximo de vértices.")
                pos = _parse_position(pt, "geometry")
                lon, lat = float(pos[0]), float(pos[1])
                if first_pos is None:
                    first_pos = pos
                last_pos = pos
                xs.append(lon)
                ys.append(lat)
            if first_pos != last_pos:
                raise SchemaChangedError(
                    "Anillo de polígono abierto en api-features "
                    "(la primera y la última posición deben coincidir).",
                    detail=f"inicio={first_pos}, fin={last_pos}",
                )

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
        raw_id = feat.get("id")
        if raw_id is None or (isinstance(raw_id, str) and not raw_id.strip()):
            raise SchemaChangedError("Feature sin identificador 'id' en administrativeunit.")
        props = feat.get("properties")
        if not isinstance(props, dict):
            raise SchemaChangedError("Feature sin objeto 'properties' en api-features.")

        name = _require_non_empty_str(props.get("nameunit"), "properties.nameunit")
        level = _require_non_empty_str(
            props.get("nationallevelname"), "properties.nationallevelname"
        )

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
        geometry: dict[str, Any] | None = None
        if include_geometry:
            if not isinstance(raw_geom, dict):
                raise SchemaChangedError(
                    "Se solicitó geometría completa pero el servicio devolvió geometry=null."
                )
            computed_bbox = _validate_polygon_rings(raw_geom)
            geometry = raw_geom
            if bbox_list is None:
                bbox_list = computed_bbox

        return AdminUnit(
            id=str(raw_id),
            name=name,
            level=level,
            national_code=_optional_str(props.get("nationalcode")),
            country=_optional_str(props.get("country")),
            codnut1=_optional_str(props.get("codnut1")),
            codnut2=_optional_str(props.get("codnut2")),
            codnut3=_optional_str(props.get("codnut3")),
            bbox=bbox_list,
            geometry=geometry,
        )

    @staticmethod
    def _next_link(data: dict[str, Any], current_url: str) -> str | None:
        links = data.get("links")
        if not isinstance(links, list):
            return None
        for link in links:
            if isinstance(link, dict) and link.get("rel") == "next":
                href = link.get("href")
                if isinstance(href, str) and href.strip():
                    resolved = urljoin(current_url, href.strip())
                    parsed = urlparse(resolved)
                    if parsed.scheme.lower() != "https" or (
                        parsed.netloc.lower() != FEATURES_IGN_HOST
                    ):
                        raise SchemaChangedError(
                            "Enlace de paginación 'next' apunta a un origen o protocolo inválido.",
                            detail=f"href={resolved}",
                        )
                    return resolved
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
        """Query administrativeunit with bounded pagination and origin checks."""
        if max_features < 1:
            raise UsageError("--max-features debe ser al menos 1.")
        url, params = self.build_admin_units_request(
            name=name,
            bbox=bbox,
            include_geometry=include_geometry,
            max_features=max_features,
        )
        target_level = _normalize_level(level)
        page_limit = int(params["limit"])
        max_pages = max(MAX_PAGINATION_PAGES, math.ceil(max_features / page_limit))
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
                    raise SchemaChangedError(
                        "Bucle detectado en los enlaces de paginación 'next'.",
                        detail=f"url={next_url}",
                    )
                if page >= max_pages:
                    raise UpstreamError(
                        f"Paginación interrumpida al alcanzar el límite de "
                        f"{max_pages} páginas.",
                        hint="Acota la consulta con --name, --bbox o reduce --max-features.",
                    )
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
            try:
                if resp.url:
                    seen_urls.add(resp.url)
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
                    next_url = None
                    break
                candidate_next = self._next_link(data, resp.url or next_url)
                if (
                    len(units) < max_features
                    and candidate_next is not None
                    and candidate_next in seen_urls
                ):
                    raise SchemaChangedError(
                        "Bucle detectado en los enlaces de paginación 'next'.",
                        detail=f"url={candidate_next}",
                        upstream={"http_status": resp.status_code, "url": resp.url},
                    )
                next_url = candidate_next
            except SchemaChangedError:
                self.client.invalidate_cache(resp)
                raise
            next_params = None
            page += 1

        total_elapsed = sum(r.elapsed_ms for r in responses)
        all_cached = all(r.cached for r in responses)
        dates = [r.retrieved_at for r in responses if r.retrieved_at]
        agg_retrieved = min(dates) if dates else ""
        agg_resp = replace(
            responses[-1],
            elapsed_ms=total_elapsed,
            cached=all_cached,
            retrieved_at=agg_retrieved,
        )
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
        raw_id = feat.get("id")
        if raw_id is None or (isinstance(raw_id, str) and not raw_id.strip()):
            raise SchemaChangedError("Feature sin identificador 'id' en namedplace.")
        props = feat.get("properties")
        if not isinstance(props, dict):
            raise SchemaChangedError("Feature sin objeto 'properties' en namedplace.")

        label = _require_non_empty_str(props.get("etiqueta"), "properties.etiqueta")

        geom = feat.get("geometry")
        if not isinstance(geom, dict) or geom.get("type") != "Point":
            raise SchemaChangedError("Topónimo sin geometría Point válida en namedplace.")
        lon, lat = _parse_lon_lat(geom.get("coordinates"), "namedplace.geometry")

        return ToponymResult(
            id=str(raw_id),
            label=label,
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
        try:
            if not isinstance(data, dict) or not isinstance(data.get("features"), list):
                raise SchemaChangedError(
                    "La respuesta de namedplace no es una FeatureCollection válida.",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )
            results = [self._parse_toponym_feature(feat) for feat in data["features"]]
        except SchemaChangedError:
            self.client.invalidate_cache(resp)
            raise
        return results, resp
