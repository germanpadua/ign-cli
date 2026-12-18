# SPDX-License-Identifier: MIT
"""Adapter for IGN WMS services (ign-base, pnoa-ma, pnoa-historico)."""

from __future__ import annotations

import re
from typing import Any, Literal

from ign_cli.cache import TTL_CAPABILITIES
from ign_cli.errors import NoDataError, SchemaChangedError, UsageError
from ign_cli.geo import BBox
from ign_cli.http import HttpClient, HttpResponse, is_blank_image, read_image_dimensions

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
        mime, resp = self.client.get_image(
            url,
            params=params,
            min_bytes=1,
            expected_mime=f"image/{img_format}",
            cache_ttl_s=0,
        )
        dims = read_image_dimensions(resp.content)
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
        width: int = 1024,
        height: int = 768,
        img_format: Literal["png", "jpeg"] = "jpeg",
    ) -> tuple[bytes, str, str, HttpResponse]:
        """Download current PNOA or historic orthoimagery, rejecting empty tiles."""
        if year is None:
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
        mime, resp = self.client.get_image(
            url,
            params=params,
            min_bytes=1,
            expected_mime=f"image/{img_format}",
            cache_ttl_s=0,
        )
        dims = read_image_dimensions(resp.content)
        if dims != (width, height):
            raise SchemaChangedError(
                f"Las dimensiones de la ortofoto ({dims}) no coinciden con {width}x{height}.",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )
        try:
            blank = is_blank_image(resp.content, mime)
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

    def list_historic_layers(self) -> tuple[list[dict[str, Any]], HttpResponse]:
        """Fetch and parse available historic layers from pnoa-historico GetCapabilities."""
        params = {
            "SERVICE": "WMS",
            "VERSION": "1.3.0",
            "REQUEST": "GetCapabilities",
        }
        root, resp = self.client.get_xml(
            WMS_PNOA_HISTORICO_URL,
            params=params,
            cache_ttl_s=TTL_CAPABILITIES,
        )
        local_root = root.tag.rsplit("}", 1)[-1]
        if local_root not in ("WMS_Capabilities", "WMT_MS_Capabilities"):
            self.client.invalidate_cache(resp)
            raise SchemaChangedError(
                "La respuesta GetCapabilities no tiene una raíz WMS válida.",
                detail=f"Raíz XML: {local_root}",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )

        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for elem in root.iter():
            if elem.tag.rsplit("}", 1)[-1] != "Layer":
                continue
            name: str | None = None
            title: str | None = None
            for child in elem:
                local = child.tag.rsplit("}", 1)[-1]
                if local == "Name" and child.text:
                    name = child.text.strip()
                elif local == "Title" and child.text:
                    title = child.text.strip()
            if not name or name in seen:
                continue
            if name in _SKIP_CAPABILITY_LAYERS or name.startswith("estilo-"):
                continue
            seen.add(name)
            entry: dict[str, Any] = {"layer": name}
            if title:
                entry["title"] = title
            match = _PNOA_YEAR_RE.match(name)
            if match:
                entry["year"] = int(match.group(1))
            items.append(entry)

        return items, resp
