# SPDX-License-Identifier: MIT
"""CLI command: ign dem."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, cast

import click

from ign_cli.adapters.processes import ProcessesAdapter
from ign_cli.adapters.wcs import (
    WcsAdapter,
    estimate_wcs_dimensions,
    resolve_coverage,
)
from ign_cli.attribution import dem_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import UsageError
from ign_cli.geo import BBox, parse_bbox
from ign_cli.http import HttpResponse
from ign_cli.images import verify_geotiff
from ign_cli.models import DemDownloadResult
from ign_cli.output import build_envelope, emit_success, write_atomic_bytes


@click.command(name="dem")
@click.option(
    "--bbox",
    required=True,
    type=str,
    help="BBox minx,miny,maxx,maxy (EPSG:4326 por defecto o --crs EPSG:25830).",
)
@click.option(
    "--product",
    type=click.Choice(["mdt", "mds"], case_sensitive=False),
    default="mdt",
    show_default=True,
    help="Modelo digital del terreno (mdt) o de superficies (mds).",
)
@click.option(
    "--res",
    "resolution",
    type=int,
    default=25,
    show_default=True,
    help="Resolución en metros (mdt: 5,25,200,500,1000; mds: 5).",
)
@click.option(
    "--image-format",
    "img_format",
    type=click.Choice(["tiff", "png"], case_sensitive=False),
    default="tiff",
    show_default=True,
    help="Formato del ráster de salida.",
)
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Ruta del fichero ráster de salida (obligatoria salvo --dry-run).",
)
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help="Sobrescribe --out si ya existe.",
)
@common_options
def dem_cmd(
    config: Config,
    bbox: str,
    product: str,
    resolution: int,
    img_format: str,
    out: Path | None,
    force: bool,
) -> None:
    """Descarga un recorte MDT o MDS en GeoTIFF/PNG vía WCS 2.0.1 (máx. 4096x4096 px).

    Ejemplos:

      ign dem --bbox 439800,4474600,440000,4474800 --crs EPSG:25830 --res 25 --out mdt.tif

      ign dem --bbox -3.72,40.40,-3.71,40.41 --res 25 --out mdt.tif
    """
    prod = product.lower()
    host, url, coverage_id = resolve_coverage(prod, resolution)
    fmt = cast(Literal["tiff", "png"], img_format.lower())
    attr = dem_attribution(prod, resolution)

    if config.crs not in ("EPSG:25830", "EPSG:4326", "EPSG:4258", "CRS84"):
        raise UsageError(
            f"dem solo admite EPSG:25830 o CRS geográfico (EPSG:4326/4258/CRS84), no {config.crs}.",
            hint="Usa --crs EPSG:25830 (metros) o --crs EPSG:4326 (grados).",
        )

    parsed_bbox = parse_bbox(bbox, crs=config.crs)

    if config.dry_run:
        if parsed_bbox.crs == "EPSG:25830":
            width, height = estimate_wcs_dimensions(parsed_bbox, resolution)
            req_url, params = WcsAdapter.build_getcoverage_request(
                url, coverage_id, parsed_bbox, img_format=fmt
            )
            extra = {"coverage": coverage_id, "width": width, "height": height}
        else:
            req_url = url
            params = {
                "SERVICE": "WCS",
                "VERSION": "2.0.1",
                "REQUEST": "GetCoverage",
                "coverageId": coverage_id,
                "subset": [
                    "x(<min_x_25830>,<max_x_25830>)",
                    "y(<min_y_25830>,<max_y_25830>)",
                ],
                "format": f"image/{fmt}",
            }
            extra = {
                "coverage": coverage_id,
                "input_bbox": parsed_bbox.as_list(),
                "input_crs": parsed_bbox.crs,
                "note": (
                    "El bbox geográfico se transformará (4 esquinas) a EPSG:25830 "
                    "antes de GetCoverage."
                ),
            }
        emit_dry_run(
            "dem",
            method="GET",
            url=req_url,
            params=params,
            source=host,
            attribution=attr,
            config=config,
            extra=extra,
        )
        return

    if out is None:
        raise UsageError(
            "Debes indicar --out PATH para guardar el ráster.",
            hint="Ejemplo: ign dem --bbox 439800,4474600,440000,4474800 --crs 25830 --out mdt.tif",
        )
    if out.exists() and not force:
        raise UsageError(
            f"El fichero de salida ya existe: {out}",
            hint="Usa --force para sobrescribir.",
        )

    operations = []
    with make_http_client(config) as client:
        if parsed_bbox.crs == "EPSG:25830":
            bbox_25830 = parsed_bbox
        else:
            proc = ProcessesAdapter(client)
            corners = (
                (parsed_bbox.min_x, parsed_bbox.min_y),
                (parsed_bbox.min_x, parsed_bbox.max_y),
                (parsed_bbox.max_x, parsed_bbox.min_y),
                (parsed_bbox.max_x, parsed_bbox.max_y),
            )
            transformed = []
            for idx, (cx, cy) in enumerate(corners):
                if idx > 0 and config.pause_s > 0:
                    client._sleep(config.pause_s)
                pt, operation = proc.transform_point(
                    cx, cy, from_crs=parsed_bbox.crs, to_crs="EPSG:25830"
                )
                operations.append(operation)
                transformed.append(pt)
            xs = [pt.x for pt in transformed]
            ys = [pt.y for pt in transformed]
            bbox_25830 = BBox(
                min_x=round(min(xs), 3),
                min_y=round(min(ys), 3),
                max_x=round(max(xs), 3),
                max_y=round(max(ys), 3),
                crs="EPSG:25830",
            )

        data, mime, coverage, width, height, resp = WcsAdapter(client).get_coverage(
            bbox_25830,
            product=prod,
            resolution=resolution,
            img_format=fmt,
        )

    resp = HttpResponse.aggregate([*operations, resp])
    warnings = []
    if fmt == "tiff" and not verify_geotiff(data, bbox_25830.as_list(), resolution, width, height):
        warnings.append("No se pudo verificar toda la georreferenciación del TIFF.")
    written = write_atomic_bytes(out, data, force=force)
    result = DemDownloadResult(
        file=str(out),
        bytes=written,
        coverage=coverage,
        width=width,
        height=height,
        format=mime,
        bbox_25830=bbox_25830.as_list(),
    )
    env = build_envelope(
        "dem",
        [result.to_dict()],
        source=host,
        attribution=attr,
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs="EPSG:25830",
        warnings=warnings,
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
