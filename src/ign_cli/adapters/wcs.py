# SPDX-License-Identifier: MIT
"""Adapter for IGN/IDEE WCS 2.0.1 MDT and MDS coverage services."""

from __future__ import annotations

import math
from typing import Any, Literal

from ign_cli.errors import SchemaChangedError, UsageError
from ign_cli.geo import BBox
from ign_cli.http import HttpClient, HttpResponse, read_image_dimensions

WCS_MDT_HOST = "servicios.idee.es"
WCS_MDT_URL = f"https://{WCS_MDT_HOST}/wcs-inspire/mdt"
WCS_MDS_HOST = "wcs-mds.idee.es"
WCS_MDS_URL = f"https://{WCS_MDS_HOST}/mds"

MAX_WCS_PIXELS = 4096

MDT_COVERAGES: dict[int, str] = {
    5: "Elevacion25830_5",
    25: "Elevacion25830_25",
    200: "Elevacion25830_200",
    500: "Elevacion25830_500",
    1000: "Elevacion25830_1000",
}
MDS_COVERAGES: dict[int, str] = {
    5: "mds05",
}


def resolve_coverage(product: str, resolution: int) -> tuple[str, str, str]:
    """Return (host, endpoint_url, coverage_id) for product ('mdt'|'mds') and resolution."""
    prod = product.strip().lower()
    if prod == "mdt":
        cov = MDT_COVERAGES.get(resolution)
        if cov is None:
            valid = ", ".join(str(k) for k in sorted(MDT_COVERAGES))
            raise UsageError(
                f"Resolución no soportada para MDT: {resolution} m.",
                hint=f"Resoluciones válidas para mdt: {valid}.",
            )
        return WCS_MDT_HOST, WCS_MDT_URL, cov
    if prod == "mds":
        cov = MDS_COVERAGES.get(resolution)
        if cov is None:
            valid = ", ".join(str(k) for k in sorted(MDS_COVERAGES))
            raise UsageError(
                f"Resolución no soportada para MDS: {resolution} m.",
                hint=f"Resoluciones válidas para mds: {valid}.",
            )
        return WCS_MDS_HOST, WCS_MDS_URL, cov
    raise UsageError(
        f"Producto DEM no soportado: {product!r}",
        hint="Usa --product mdt o --product mds.",
    )


def estimate_wcs_dimensions(bbox_25830: BBox, resolution: int) -> tuple[int, int]:
    """Compute output pixel width/height in EPSG:25830 and enforce WCS 4096 px limit."""
    if resolution <= 0:
        raise UsageError(f"Resolución inválida: {resolution}")
    width = max(1, math.ceil((bbox_25830.max_x - bbox_25830.min_x) / resolution))
    height = max(1, math.ceil((bbox_25830.max_y - bbox_25830.min_y) / resolution))
    if width > MAX_WCS_PIXELS or height > MAX_WCS_PIXELS:
        raise UsageError(
            f"El recorte solicitado ({width}x{height} px a {resolution} m) "
            f"supera el máximo WCS de {MAX_WCS_PIXELS}x{MAX_WCS_PIXELS} px.",
            hint="Reduce el --bbox o aumenta --res (p. ej. 25 o 200).",
        )
    return width, height


class WcsAdapter:
    """Client adapter for WCS 2.0.1 GetCoverage on servicios.idee.es / wcs-mds.idee.es."""

    def __init__(self, client: HttpClient) -> None:
        self.client = client

    @staticmethod
    def build_getcoverage_request(
        url: str,
        coverage_id: str,
        bbox_25830: BBox,
        *,
        img_format: Literal["tiff", "png"] = "tiff",
    ) -> tuple[str, dict[str, Any]]:
        """Build WCS 2.0.1 GetCoverage URL and params with x/y subsets in EPSG:25830."""
        params: dict[str, Any] = {
            "SERVICE": "WCS",
            "VERSION": "2.0.1",
            "REQUEST": "GetCoverage",
            "coverageId": coverage_id,
            "subset": [
                f"x({bbox_25830.min_x},{bbox_25830.max_x})",
                f"y({bbox_25830.min_y},{bbox_25830.max_y})",
            ],
            "format": f"image/{img_format}",
        }
        return url, params

    def get_coverage(
        self,
        bbox_25830: BBox,
        *,
        product: str = "mdt",
        resolution: int = 25,
        img_format: Literal["tiff", "png"] = "tiff",
    ) -> tuple[bytes, str, str, int, int, HttpResponse]:
        """Download a cropped MDT/MDS raster after checking the 4096 px WCS limit."""
        _, url, coverage_id = resolve_coverage(product, resolution)
        est_w, est_h = estimate_wcs_dimensions(bbox_25830, resolution)
        req_url, params = self.build_getcoverage_request(
            url,
            coverage_id,
            bbox_25830,
            img_format=img_format,
        )
        mime, resp = self.client.get_image(
            req_url,
            params=params,
            min_bytes=1,
            expected_mime=f"image/{img_format}",
            cache_ttl_s=0,
        )
        real_dims = read_image_dimensions(resp.content)
        if real_dims is None:
            raise SchemaChangedError(
                "No se pudieron leer las dimensiones reales del ráster WCS.",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )
        width, height = real_dims
        return resp.content, mime, coverage_id, width, height, resp
