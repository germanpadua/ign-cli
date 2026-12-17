# SPDX-License-Identifier: MIT
"""CLI command: ign ortho."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, cast

import click

from ign_cli.adapters.maps import (
    WMS_HOST,
    WMS_PNOA_HISTORICO_URL,
    WMS_PNOA_MA_URL,
    MapsAdapter,
    estimate_image_bytes,
    parse_size,
    resolve_historic_layer,
)
from ign_cli.attribution import pnoa_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.geo import parse_bbox
from ign_cli.models import ImageDownloadResult
from ign_cli.output import build_envelope, emit_success, write_atomic_bytes


@click.command(name="ortho")
@click.option(
    "--bbox",
    type=str,
    default=None,
    help="BBox minlon,minlat,maxlon,maxlat (obligatorio salvo --list-years).",
)
@click.option(
    "--year",
    type=str,
    default=None,
    help="Año PNOA (ej. 2020) o nombre de capa histórica (ej. AMS_1956-1957).",
)
@click.option(
    "--list-years",
    is_flag=True,
    default=False,
    help="Lista las capas históricas disponibles en pnoa-historico.",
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
    type=click.Choice(["jpeg", "png"], case_sensitive=False),
    default="jpeg",
    show_default=True,
    help="Formato de imagen de salida.",
)
@click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Ruta del fichero de imagen de salida (obligatoria para descargar).",
)
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help="Sobrescribe --out si ya existe.",
)
@common_options
def ortho_cmd(
    config: Config,
    bbox: str | None,
    year: str | None,
    list_years: bool,
    size: str,
    img_format: str,
    out: Path | None,
    force: bool,
) -> None:
    """Descarga ortofotos PNOA actuales o históricas, o lista años disponibles.

    Ejemplos:

      ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid-2020.jpg

      ign ortho --list-years
    """
    if year is not None:
        year = year.strip()
        if not year:
            raise UsageError("El parámetro --year no puede estar vacío.")

    if list_years:
        attr = pnoa_attribution()
        params = {"SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetCapabilities"}
        if config.dry_run:
            emit_dry_run(
                "ortho",
                method="GET",
                url=WMS_PNOA_HISTORICO_URL,
                params=params,
                source=WMS_HOST,
                attribution=attr,
                config=config,
            )
            return
        with make_http_client(config) as client:
            layers, resp = MapsAdapter(client).list_historic_layers()
        if not layers:
            raise NoDataError("No se encontraron capas históricas en GetCapabilities.")
        env = build_envelope(
            "ortho",
            layers,
            source=WMS_HOST,
            attribution=attr,
            elapsed_ms=resp.elapsed_ms,
            cached=resp.cached,
            retrieved_at=resp.retrieved_at or None,
            request=resp.provenance_dict() if config.provenance else None,
        )
        emit_success(env, config.format)
        return

    if bbox is None:
        raise UsageError(
            "Debes indicar --bbox minlon,minlat,maxlon,maxlat (o usar --list-years).",
            hint="Ejemplo: ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid.jpg",
        )

    parsed_bbox = parse_bbox(bbox, crs=config.crs)
    width, height = parse_size(size)
    fmt = cast(Literal["png", "jpeg"], img_format.lower())
    attr = pnoa_attribution(year)

    warnings: list[str] = []
    if not parsed_bbox.is_within_spain():
        warnings.append("El bbox indicado está fuera del ámbito habitual de España.")

    if config.dry_run:
        if year is None:
            base_url = WMS_PNOA_MA_URL
            wms_layer = "OI.OrthoimageCoverage"
        else:
            base_url = WMS_PNOA_HISTORICO_URL
            wms_layer = resolve_historic_layer(year)
        url, params = MapsAdapter.build_getmap_request(
            base_url,
            wms_layer,
            parsed_bbox,
            width,
            height,
            img_format=fmt,
        )
        emit_dry_run(
            "ortho",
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
            "Debes indicar --out PATH para guardar la ortofoto.",
            hint="Ejemplo: ign ortho --bbox -3.72,40.40,-3.68,40.43 --out ortho.jpg",
        )
    if out.exists() and not force:
        raise UsageError(
            f"El fichero de salida ya existe: {out}",
            hint="Usa --force para sobrescribir.",
        )

    with make_http_client(config) as client:
        data, mime, wms_layer, resp = MapsAdapter(client).get_ortho(
            parsed_bbox,
            year=year,
            width=width,
            height=height,
            img_format=fmt,
        )

    written = write_atomic_bytes(out, data, force=force)
    result = ImageDownloadResult(
        file=str(out),
        bytes=written,
        width=width,
        height=height,
        content_type=mime,
        layer=wms_layer,
        bbox=parsed_bbox.as_list(),
        crs=parsed_bbox.crs,
        year=year,
    )
    env = build_envelope(
        "ortho",
        [result.to_dict()],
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
