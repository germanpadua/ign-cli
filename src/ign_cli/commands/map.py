# SPDX-License-Identifier: MIT
"""CLI command: ign map."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, cast

import click

from ign_cli.adapters.maps import (
    MAP_LAYERS,
    WMS_HOST,
    MapsAdapter,
    estimate_image_bytes,
    parse_size,
)
from ign_cli.attribution import default_attribution, pnoa_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.commands.raster import save_image, world_path
from ign_cli.config import Config
from ign_cli.errors import UsageError
from ign_cli.geo import parse_bbox
from ign_cli.models import ImageDownloadResult
from ign_cli.output import build_envelope, emit_success


@click.command(name="map")
@click.option(
    "--bbox",
    required=True,
    type=str,
    help="BBox minlon,minlat,maxlon,maxlat (ej. -2.50,36.80,-2.42,36.88).",
)
@click.option(
    "--layer",
    type=click.Choice(["ign-base", "pnoa", "ortofoto"], case_sensitive=False),
    default="ign-base",
    show_default=True,
    help="Capa base del mapa.",
)
@click.option(
    "--size",
    type=str,
    default="1024x768",
    show_default=True,
    help="Dimensiones en píxeles WxH (máx. 4096x4096).",
)
@click.option(
    "--image-format",
    "img_format",
    type=click.Choice(["png", "jpeg"], case_sensitive=False),
    default="png",
    show_default=True,
    help="Formato de imagen de salida.",
)
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Ruta del fichero de imagen de salida (obligatoria salvo --dry-run).",
)
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help="Sobrescribe --out si ya existe.",
)
@click.option("--world-file", is_flag=True, help="Guarda .pgw o .jgw junto al mapa.")
@common_options
def map_cmd(
    config: Config,
    bbox: str,
    layer: str,
    size: str,
    img_format: str,
    out: Path | None,
    force: bool,
    world_file: bool,
) -> None:
    """Descarga una imagen de mapa base u ortofoto para un bbox vía WMS 1.3.0.

    Ejemplo:

      ign map --bbox -2.50,36.80,-2.42,36.88 --layer ign-base --size 1024x768 --out almeria.png
    """
    parsed_bbox = parse_bbox(bbox, crs=config.crs)
    width, height = parse_size(size)
    fmt = cast(Literal["png", "jpeg"], img_format.lower())
    layer_key = layer.lower()
    attr = pnoa_attribution() if layer_key in ("pnoa", "ortofoto") else default_attribution()

    warnings: list[str] = []
    if not parsed_bbox.is_within_spain():
        warnings.append("El bbox indicado está fuera del ámbito habitual de España.")

    if config.dry_run:
        base_url, wms_layer = MAP_LAYERS[layer_key]
        url, params = MapsAdapter.build_getmap_request(
            base_url,
            wms_layer,
            parsed_bbox,
            width,
            height,
            img_format=fmt,
        )
        emit_dry_run(
            "map",
            method="GET",
            url=url,
            params=params,
            source=WMS_HOST,
            attribution=attr,
            config=config,
            extra={
                "width": width,
                "height": height,
                "estimated_bytes": estimate_image_bytes(width, height, fmt),
            },
        )
        return

    if out is None:
        raise UsageError(
            "Debes indicar --out PATH para guardar la imagen.",
            hint="Ejemplo: ign map --bbox -2.50,36.80,-2.42,36.88 --out mapa.png",
        )
    if out.exists() and not force:
        raise UsageError(
            f"El fichero de salida ya existe: {out}",
            hint="Usa --force para sobrescribir.",
        )

    sidecar = world_path(out, fmt, force) if world_file else None
    with make_http_client(config) as client:
        data, mime, wms_layer, resp = MapsAdapter(client).get_map(
            parsed_bbox,
            layer_alias=layer_key,
            width=width,
            height=height,
            img_format=fmt,
        )

    saved = save_image(out, data, force, sidecar, parsed_bbox, width, height)
    result = ImageDownloadResult(
        file=str(out),
        bytes=saved["bytes"],
        width=width,
        height=height,
        content_type=mime,
        layer=wms_layer,
        bbox=parsed_bbox.as_list(),
        crs=parsed_bbox.crs,
    )
    env = build_envelope(
        "map",
        [{**result.to_dict(), **saved}],
        source=WMS_HOST,
        attribution=attr,
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs=parsed_bbox.crs,
        warnings=warnings or None,
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
