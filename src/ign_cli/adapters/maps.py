# SPDX-License-Identifier: MIT
"""Adapter for IGN WMS services (ign-base, pnoa-ma, pnoa-historico)."""

from __future__ import annotations

import re
from typing import Any, Literal
from urllib.parse import quote, urlencode
from xml.etree import ElementTree as ET

from ign_cli.cache import TTL_CAPABILITIES
from ign_cli.errors import NoDataError, SchemaChangedError, UsageError
from ign_cli.geo import BBox
from ign_cli.http import HttpClient, HttpResponse, is_blank_image

WMS_HOST = "www.ign.es"
WMS_IGN_BASE_URL = f"https://{WMS_HOST}/wms-inspire/ign-base"
WMS_PNOA_MA_URL = f"https://{WMS_HOST}/wms-inspire/pnoa-ma"
WMS_PNOA_HISTORICO_URL = f"https://{WMS_HOST}/wms/pnoa-historico"

MAX_WMS_PIXELS = 4096

MAP_LAYERS: dict[str, tuple[str, str]] = {
    "ign-base": (WMS_IGN_BASE_URL, "IGNBaseTodo"),
    "pnoa": (WMS_PNOA_MA_URL, "OI.OrthoimageCoverage"),
    "ortofoto": (WMS_PNOA_MA_URL, "OI.OrthoimageCoverage"),
}

_SKIP_CAPABILITY_LAYERS = frozenset(
    {
        "PNOA_Historico",
        "infoVuelos",
        "infoExpeditasLIDAR",
    }
)
_PNOA_YEAR_RE = re.compile(r"^PNOA(\d{4})$")


def parse_size(raw: str) -> tuple[int, int]:
    """Parse 'WxH' into validated (width, height) within [1, 4096]."""
    parts = raw.strip().lower().split("x")
    if len(parts) != 2:
        raise UsageError(
            f"Tamaño inválido: {raw!r}",
            hint="Usa WxH entre 1 y 4096 (ejemplo: 1024x768).",
        )
    try:
        width = int(parts[0].strip())
        height = int(parts[1].strip())
    except ValueError as exc:
        raise UsageError(
            f"Tamaño no numérico: {raw!r}",
            hint="Usa WxH entre 1 y 4096 (ejemplo: 1024x768).",
        ) from exc

    if not (1 <= width <= MAX_WMS_PIXELS and 1 <= height <= MAX_WMS_PIXELS):
        raise UsageError(
            f"Dimensiones fuera de rango [1, {MAX_WMS_PIXELS}]: {width}x{height}",
            hint="Usa WxH entre 1 y 4096 (ejemplo: 1024x768).",
        )
    return width, height


def resolve_historic_layer(year: str) -> str:
    """Map a 4-digit year to PNOA{year}, or return an explicit historic layer name."""
    cleaned = year.strip()
    if not cleaned:
        raise UsageError("El parámetro --year no puede estar vacío.")
    if cleaned in {"1956", "1957"}:
        return "AMS_1956-1957"
    if cleaned.isascii() and cleaned.isdigit() and len(cleaned) == 4:
        return f"PNOA{cleaned}"
    return cleaned


def estimate_image_bytes(width: int, height: int, img_format: str) -> int:
    """Estimate uncompressed/typical output image size in bytes for --dry-run."""
    pixels = width * height
    if img_format.lower() == "jpeg":
        return pixels
    return pixels * 3


class MapsAdapter:
    """Client adapter for IGN WMS 1.3.0 GetMap and GetCapabilities."""

    def __init__(self, client: HttpClient) -> None:
        self.client = client

    @staticmethod
    def build_getmap_request(
        url: str,
        layer: str,
        bbox: BBox,
        width: int,
        height: int,
        *,
        img_format: Literal["png", "jpeg"] = "png",
    ) -> tuple[str, dict[str, Any]]:
        """Build WMS 1.3.0 GetMap URL and query params with proper CRS axis order."""
        wms_crs = "CRS:84" if bbox.crs == "CRS84" else bbox.crs
        params: dict[str, Any] = {
            "SERVICE": "WMS",
            "VERSION": "1.3.0",
            "REQUEST": "GetMap",
            "LAYERS": layer,
            "STYLES": "",
            "CRS": wms_crs,
            "BBOX": bbox.to_wms_130(),
            "WIDTH": width,
            "HEIGHT": height,
            "FORMAT": f"image/{img_format}",
        }
        return url, params

    def get_map(
        self,
        bbox: BBox,
        *,
        layer_alias: str = "ign-base",
        width: int = 1024,
        height: int = 768,
        img_format: Literal["png", "jpeg"] = "png",
    ) -> tuple[bytes, str, str, HttpResponse]:
        """Download a base map or current PNOA orthoimage via WMS GetMap."""
        key = layer_alias.strip().lower()
        if key not in MAP_LAYERS:
            raise UsageError(
                f"Capa desconocida: {layer_alias!r}",
                hint=f"Capas válidas: {', '.join(sorted(MAP_LAYERS))}.",
            )
        base_url, wms_layer = MAP_LAYERS[key]
        url, params = self.build_getmap_request(
            base_url,
            wms_layer,
            bbox,
            width,
            height,
            img_format=img_format,
        )
        mime, dims, resp = self.client.get_image_with_dimensions(
            url,
            params=params,
            min_bytes=1,
            expected_mime=f"image/{img_format}",
            cache_ttl_s=0,
        )
        if dims != (width, height):
            raise SchemaChangedError(
                f"Las dimensiones de la imagen ({dims}) no coinciden con {width}x{height}.",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )
        return resp.content, mime, wms_layer, resp

    def get_ortho(
        self,
        bbox: BBox,
        *,
        year: str | None = None,
        target: tuple[str, str] | None = None,
        allow_blank: bool = False,
        width: int = 1024,
        height: int = 768,
        img_format: Literal["png", "jpeg"] = "jpeg",
    ) -> tuple[bytes, str, str, HttpResponse]:
        """Download current PNOA or historic orthoimagery, rejecting empty tiles."""
        if target:
            base_url, wms_layer = target
        elif year is None:
            base_url = WMS_PNOA_MA_URL
            wms_layer = "OI.OrthoimageCoverage"
        else:
            base_url = WMS_PNOA_HISTORICO_URL
            wms_layer = resolve_historic_layer(year)

        url, params = self.build_getmap_request(
            base_url,
            wms_layer,
            bbox,
            width,
            height,
            img_format=img_format,
        )
        # IDEM reads form-encoded "+" literally in WMS layer identifiers.
        encoded = " " in wms_layer
        if encoded:
            url += "?" + urlencode(params, quote_via=quote)
        mime, dims, resp = self.client.get_image_with_dimensions(
            url,
            params=None if encoded else params,
            min_bytes=1,
            expected_mime=f"image/{img_format}",
            cache_ttl_s=0,
        )
        if dims != (width, height):
            raise SchemaChangedError(
                f"Las dimensiones de la ortofoto ({dims}) no coinciden con {width}x{height}.",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )
        try:
            blank = not allow_blank and is_blank_image(resp.content, mime)
        except SchemaChangedError as exc:
            if not exc.upstream:
                exc.upstream = {"http_status": resp.status_code, "url": resp.url}
            raise
        if blank:
            raise NoDataError(
                "La ortofoto devuelta es uniforme y no contiene cobertura útil (tesela vacía).",
                detail=f"{len(resp.content)} bytes ({width}x{height}, {mime})",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )
        return resp.content, mime, wms_layer, resp

    def list_historic_layers(
        self,
        url: str = WMS_PNOA_HISTORICO_URL,
        prefixes: tuple[str, ...] = (),
        area: BBox | None = None,
        *,
        fresh: bool = False,
    ) -> tuple[list[dict[str, Any]], HttpResponse]:
        """List imagery layers advertised by the selected WMS GetCapabilities."""
        params = {
            "SERVICE": "WMS",
            "VERSION": "1.3.0",
            "REQUEST": "GetCapabilities",
        }
        root, resp = self.client.get_xml(
            url,
            params=params,
            cache_ttl_s=0 if fresh else TTL_CAPABILITIES,
        )
        local_root = root.tag.rsplit("}", 1)[-1]
        if local_root not in ("WMS_Capabilities", "WMT_MS_Capabilities"):
            self.client.invalidate_cache(resp)
            raise SchemaChangedError(
                "La respuesta GetCapabilities no tiene una raíz WMS válida.",
                detail=f"Raíz XML: {local_root}",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )

        if fresh and (root.get("version") != "1.3.0" or root.find(".//{*}GetMap") is None):
            raise SchemaChangedError("Se requiere WMS 1.3.0 con GetMap.")
        terms = root.findtext("./{*}Service/{*}AccessConstraints", "")
        formats = [
            e.text
            for e in root.findall(".//{*}GetMap/{*}Format")
            if e.text in ("image/png", "image/jpeg")
        ]
        if fresh and not formats:
            raise SchemaChangedError("GetMap no anuncia PNG ni JPEG.")
        items: list[dict[str, Any]] = []
        by_name: dict[str, dict[str, Any]] = {}
        direct_extent_names: set[str] = set()

        def walk(elem: ET.Element, inherited: tuple[float, float, float, float] | None) -> None:
            next_inherited = inherited
            if elem.tag.rsplit("}", 1)[-1] == "Layer":
                direct_ext, direct_src = geographic_extent(elem)
                if direct_ext is not None:
                    extent, source = direct_ext, direct_src
                    next_inherited = direct_ext
                elif _has_declared_geographic_box(elem):
                    extent, source = None, "unknown"
                    next_inherited = None
                elif inherited is not None:
                    extent, source = inherited, "inherited"
                    next_inherited = inherited
                else:
                    extent, source = None, "unknown"
                    next_inherited = None

                name: str | None = None
                title: str | None = None
                for child in elem:
                    local = child.tag.rsplit("}", 1)[-1]
                    if local == "Name" and child.text:
                        name = child.text.strip()
                    elif local == "Title" and child.text:
                        title = child.text.strip()
                if name:
                    if name in by_name:
                        if (
                            (area or fresh)
                            and direct_ext is not None
                            and name not in direct_extent_names
                        ):
                            existing = by_name[name]
                            if fresh:
                                existing["extent_source"] = direct_src
                                existing["extent"] = list(direct_ext)
                            if area:
                                existing["coverage"] = extent_status(area, *direct_ext)
                            direct_extent_names.add(name)
                    elif (
                        name not in _SKIP_CAPABILITY_LAYERS
                        and not name.startswith("estilo-")
                        and not name.lower().endswith("_quickbird")
                        and (not prefixes or name.lower().startswith(prefixes))
                    ):
                        entry: dict[str, Any] = {"layer": name}
                        if title:
                            entry["title"] = title
                        match = _PNOA_YEAR_RE.match(name)
                        if match:
                            entry["year"] = int(match.group(1))
                        if fresh:
                            entry["formats"] = formats
                            entry["access_constraints"] = (
                                terms if terms and terms.lower() != "none" else None
                            )
                            entry["wms_attribution"] = elem.findtext("./{*}Attribution/{*}Title")
                        if area or fresh:
                            if fresh:
                                entry["extent_source"] = source
                                if extent:
                                    entry["extent"] = list(extent)
                            if area:
                                entry["coverage"] = (
                                    extent_status(area, *extent) if extent else "unknown"
                                )
                        by_name[name] = entry
                        items.append(entry)
                        if direct_ext is not None:
                            direct_extent_names.add(name)

            for child in elem:
                walk(child, next_inherited)

        walk(root, None)

        return items, resp


def _has_declared_geographic_box(layer: ET.Element) -> bool:
    """Return True if the layer explicitly declares an angular/geographic bounding box."""
    if layer.find("{*}EX_GeographicBoundingBox") is not None:
        return True
    return any(
        box.get("CRS", "") in ("CRS:84", "EPSG:4326") for box in layer.findall("{*}BoundingBox")
    )


def geographic_extent(layer: ET.Element) -> tuple[tuple[float, float, float, float] | None, str]:
    """Prefer the WMS geographic box, falling back only to valid angular coordinates."""
    geo = layer.find("{*}EX_GeographicBoundingBox")
    if geo is not None:
        try:
            w, s, e, n = (
                float(geo.findtext("{*}" + field, ""))
                for field in (
                    "westBoundLongitude",
                    "southBoundLatitude",
                    "eastBoundLongitude",
                    "northBoundLatitude",
                )
            )
        except ValueError:
            pass
        else:
            if -180 <= w < e <= 180 and -90 <= s < n <= 90:
                return (w, s, e, n), "EX_GeographicBoundingBox"
    for box in layer.findall("{*}BoundingBox"):
        crs = box.get("CRS", "")
        if crs not in ("CRS:84", "EPSG:4326"):
            continue
        try:
            w, s, e, n = (float(box.get(field, "")) for field in ("minx", "miny", "maxx", "maxy"))
        except ValueError:
            continue
        if crs == "EPSG:4326":
            w, s, e, n = s, w, n, e
        if -180 <= w < e <= 180 and -90 <= s < n <= 90:
            return (w, s, e, n), crs
    return None, "unknown"


def extent_status(area: BBox, west: float, south: float, east: float, north: float) -> str:
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        return "unknown"
    if west >= area.max_x or east <= area.min_x or north <= area.min_y or south >= area.max_y:
        return "outside"
    if west <= area.min_x and east >= area.max_x and south <= area.min_y and north >= area.max_y:
        return "candidate"
    return "partial_extent"
