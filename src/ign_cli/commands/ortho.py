# SPDX-License-Identifier: MIT
"""CLI command: ign ortho."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, cast

import click

from ign_cli.adapters.imagery import PROVIDERS
from ign_cli.adapters.maps import (
    MapsAdapter,
    estimate_image_bytes,
    parse_size,
)
from ign_cli.adapters.providers import describe, layers_for, snapshot
from ign_cli.adapters.timeline import around, local_layers
from ign_cli.attribution import pnoa_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.commands.catalog import GEOCODER, resolved_address
from ign_cli.commands.raster import combine, image_module, save_image, world_path
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.geo import parse_bbox
from ign_cli.http import HttpResponse
from ign_cli.images import blank_status
from ign_cli.models import ImageDownloadResult
from ign_cli.output import build_envelope, emit_success


@click.command(name="ortho")
@click.option(
    "--bbox",
    type=str,
    default=None,
    help="BBox minlon,minlat,maxlon,maxlat. Alternativa a --place.",
)
@click.option(
    "--year",
    "--layer",
    type=str,
    default=None,
    help="Año PNOA (ej. 2020) o nombre de capa histórica (ej. AMS_1956-1957).",
)
@click.option(
    "--list-years",
    is_flag=True,
    default=False,
    help="Lista las capas del proveedor seleccionado.",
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
@click.option("--place", help="Dirección o municipio del centro en CartoCiudad.")
@click.option(
    "--radius",
    type=click.IntRange(10, 50000),
    help="Metros del centro al borde con --place (1000 por defecto).",
)
@click.option("--provider", type=click.Choice(list(PROVIDERS)), default="pnoa", show_default=True)
@click.option("--list-providers", is_flag=True, help="Muestra servicios y atribuciones sin red.")
@click.option("--coverage", is_flag=True, help="Cruza la zona con las extensiones del catálogo.")
@click.option("--compare", nargs=2, help="Dos años o capas, de izquierda a derecha.")
@click.option("--world-file", is_flag=True, help="Guarda .pgw o .jgw junto a la ortofoto.")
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
    provider: str,
    place: str | None,
    radius: int | None,
    list_providers: bool,
    coverage: bool,
    compare: tuple[str, str] | None,
    world_file: bool,
) -> None:
    """Consulta y descarga ortofotos del PNOA o de servicios autonómicos.

    Ejemplos:

      ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid-2020.jpg

      ign ortho --list-years
    """
    if year is not None:
        year = year.strip()
    if radius is not None and not place:
        raise UsageError("--radius requiere --place.")
    if place is not None and (
        not place.strip()
        or bbox is not None
        or list_years
        or list_providers
        or (coverage and year is None)
        or config.crs not in ("EPSG:4326", "CRS84")
    ):
        raise UsageError("Usa --place en WGS84 para una capa concreta o consulta timeline.")

    service = PROVIDERS[provider]
    if list_providers or list_years or coverage:
        ctx = click.get_current_context()
        if ctx.get_parameter_source("size") == click.core.ParameterSource.COMMANDLINE:
            raise UsageError("--size solo está disponible para descargas.")
        if (
            not (coverage and year is not None)
            and ctx.get_parameter_source("img_format") == click.core.ParameterSource.COMMANDLINE
        ):
            raise UsageError("--image-format requiere una capa concreta.")
    if sum(map(bool, (list_years, coverage, list_providers, compare))) > 1:
        raise UsageError("Elige un único modo de ortofoto.")
    probe = coverage and year is not None
    if probe and (out or force or world_file):
        raise UsageError("--coverage no escribe ficheros.")
    if list_years or (coverage and not probe) or list_providers:
        if year is not None or out or force or world_file or (bbox is not None and not coverage):
            raise UsageError("Filtros incompatibles. Usa --coverage --bbox para filtrar por zona.")
        if list_providers:
            rows = [describe(k) for k in PROVIDERS]
            emit_success(
                build_envelope(
                    "ortho", rows, source="ign-cli", attribution="Catálogo de proveedores WMS"
                ),
                config.format,
            )
            return
        if coverage and (not bbox or config.crs not in ("EPSG:4326", "CRS84")):
            raise UsageError("--coverage requiere --bbox en EPSG:4326 o CRS84.")
        area = parse_bbox(bbox, config.crs) if bbox else None
        saved = snapshot(config, provider) if not config.dry_run else None
        if saved or service.series:
            rows = layers_for(saved, area) if saved else local_layers(provider, area)
            emit_success(
                build_envelope(
                    "ortho",
                    rows,
                    source=service.host,
                    attribution=service.credit,
                    cached=bool(saved),
                    retrieved_at=saved["retrieved_at"] if saved else None,
                    warnings=["Catálogo local. Las extensiones no confirman cobertura."],
                ),
                config.format,
            )
            return
        if config.dry_run:
            emit_dry_run(
                "ortho",
                method="GET",
                url=service.url,
                params={"SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetCapabilities"},
                source=service.host,
                attribution=service.credit,
                config=config,
            )
            return
        with make_http_client(config) as client:
            rows, resp = MapsAdapter(client).list_historic_layers(
                service.url, service.prefixes, area
            )
        if not rows:
            raise NoDataError("No se encontraron capas de ortofotos.")
        warnings = (
            ["Extensiones declaradas por WMS. La intersección no confirma píxeles útiles."]
            if coverage
            else []
        )
        emit_success(
            build_envelope(
                "ortho",
                rows,
                source=service.host,
                attribution=service.credit,
                elapsed_ms=resp.elapsed_ms,
                cached=resp.cached,
                retrieved_at=resp.retrieved_at or None,
                warnings=warnings,
                request=resp.provenance_dict() if config.provenance else None,
            ),
            config.format,
        )
        return
    if not bbox and not place:
        raise UsageError("Indica --bbox o --place para la descarga.")
    if compare and (year is not None or world_file):
        raise UsageError("--compare es incompatible con --year y --world-file.")
    if any(not item.strip() for item in (compare or (year,)) if item is not None):
        raise UsageError("Capa vacía.")
    width, height = (128, 128) if probe else parse_size(size)
    if (
        probe
        and click.get_current_context().get_parameter_source("img_format")
        == click.core.ParameterSource.DEFAULT
    ):
        img_format = "png"
    fmt = cast(Literal["png", "jpeg"], img_format.lower())
    targets = [service.resolve(item.strip() if item else None) for item in (compare or (year,))]
    attr = (
        service.credit
        if provider != "pnoa"
        else " / ".join(
            pnoa_attribution("AMS_1956-1957" if y in ("1956", "1957") else y)
            for y in (compare or (year,))
        )
    )
    sidecar: Path | None = None
    if not config.dry_run and not probe:
        if not out or (out.exists() and not force):
            raise UsageError("Indica --out y usa --force si el fichero ya existe.")
        if compare:
            image_module()
        sidecar = world_path(out, fmt, force) if world_file else None
    operations: list[HttpResponse] = []
    if place:
        attr += " / CartoCiudad CC-BY 4.0 scne.es"
        find_url = GEOCODER + "find"
        params = {"q": place.strip()}
        if config.dry_run:
            emit_dry_run(
                "ortho",
                method="GET",
                url=find_url,
                params=params,
                config=config,
                source=service.host,
                attribution=attr,
                extra=dict(
                    radius_m=radius or 1000,
                    images=[
                        dict(url=url, layer=layer, width=width, height=height)
                        for url, layer in targets
                    ],
                ),
            )
            return
        with make_http_client(config) as client:
            raw, operation = client.get_json(find_url, params=params)
            operations.append(operation)
            center = resolved_address(raw)
        bbox = around(center["lat"], center["lon"], radius or 1000).to_ogc_param()
    assert bbox is not None
    box = parse_bbox(
        bbox, "CRS84" if provider == "madrid-ciudad" and config.crs == "EPSG:4326" else config.crs
    )
    if config.dry_run:
        steps = []
        for url, layer in targets:
            _, params = MapsAdapter.build_getmap_request(
                url, layer, box, width, height, img_format=fmt
            )
            steps.append(
                dict(
                    dry_run=True,
                    method="GET",
                    url=url,
                    params=params,
                    width=width,
                    height=height,
                    estimated_bytes=estimate_image_bytes(width, height, fmt),
                )
            )
        emit_success(
            build_envelope("ortho", steps, source=service.host, attribution=attr), config.format
        )
        return
    if probe:
        with make_http_client(config) as client:
            data, mime, layer, resp = MapsAdapter(client).get_ortho(
                box, target=targets[0], width=width, height=height, img_format=fmt, allow_blank=True
            )
        resp = HttpResponse.aggregate([*operations, resp])
        blank = blank_status(data, mime)
        emit_success(
            build_envelope(
                "ortho",
                [
                    dict(
                        layer=layer,
                        selector=year,
                        bbox=box.as_list(),
                        coverage="sampled" if blank is False else "unknown",
                        sample={True: "uniform", False: "image", None: "unchecked"}[blank],
                    )
                ],
                source=service.host,
                attribution=attr,
                elapsed_ms=resp.elapsed_ms,
                retrieved_at=resp.retrieved_at or None,
                request=resp.provenance_dict() if config.provenance else None,
                warnings=["La miniatura no demuestra cobertura completa ni ausencia de datos."],
            ),
            config.format,
        )
        return
    assert out is not None
    with make_http_client(config) as client:
        images: list[bytes] = []
        responses = operations
        for target in targets:
            if images:
                client._sleep(config.pause_s)
            data, mime, layer, response = MapsAdapter(client).get_ortho(
                box, target=target, width=width, height=height, img_format=fmt
            )
            images.append(data)
            responses.append(response)
    resp = HttpResponse.aggregate(responses)
    data = combine(images, width, height, fmt) if compare else images[0]
    saved = save_image(out, data, force, sidecar, box, width, height)
    row = ImageDownloadResult(
        file=str(out),
        bytes=saved["bytes"],
        width=width * len(images),
        height=height,
        content_type=mime,
        layer=targets[0][1],
        bbox=box.as_list(),
        crs=box.crs,
        year=year,
    ).to_dict()
    if compare:
        row["selectors"] = list(compare)
        row["layers"] = [layer for _, layer in targets]
    warnings = (
        []
        if box.is_within_spain()
        else ["El bbox indicado está fuera del ámbito habitual de España."]
    )
    emit_success(
        build_envelope(
            "ortho",
            [{**row, **saved, "provider": provider}],
            source=service.host,
            attribution=attr,
            elapsed_ms=resp.elapsed_ms,
            cached=resp.cached,
            retrieved_at=resp.retrieved_at or None,
            crs=box.crs,
            warnings=warnings,
            request=resp.provenance_dict() if config.provenance else None,
        ),
        config.format,
    )
