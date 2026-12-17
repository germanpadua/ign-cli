# SPDX-License-Identifier: MIT
"""CLI command: ign search."""

from __future__ import annotations

import click

from ign_cli.adapters.features import FEATURES_IGN_HOST, FeaturesAdapter
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.geo import parse_bbox
from ign_cli.output import build_envelope, emit_success


@click.command(name="search")
@click.argument("query", required=False, default=None, type=str)
@click.option(
    "--bbox",
    type=str,
    default=None,
    help="Filtro espacial minlon,minlat,maxlon,maxlat.",
)
@click.option(
    "--limit",
    type=int,
    default=10,
    show_default=True,
    help="Número máximo de resultados (1..50).",
)
@common_options
def search_cmd(
    config: Config,
    query: str | None,
    bbox: str | None,
    limit: int,
) -> None:
    """Busca topónimos oficiales en el Nomenclátor Geográfico Básico (NGBE).

    Nota: el parámetro de consulta (etiqueta=) realiza coincidencia exacta.

    Ejemplos:

      ign search "Sierra Nevada" --limit 5

      ign search --bbox -3.45,37.00,-3.30,37.15 --limit 5
    """
    cleaned_query = query.strip() if query is not None else None
    if query is not None and not cleaned_query:
        raise UsageError("El texto de búsqueda no puede estar vacío.")
    if not cleaned_query and bbox is None:
        raise UsageError(
            "Debes indicar un texto de búsqueda o --bbox.",
            hint='Ejemplo: ign search "Sierra Nevada" --limit 5',
        )
    if not (1 <= limit <= 50):
        raise UsageError("--limit debe estar entre 1 y 50.")

    if bbox is not None and config.crs not in ("EPSG:4326", "EPSG:4258", "CRS84"):
        raise UsageError(
            f"search --bbox solo admite CRS geográfico (EPSG:4326/CRS84), no {config.crs}.",
            hint="Usa --crs EPSG:4326.",
        )

    parsed_bbox = parse_bbox(bbox, crs=config.crs) if bbox is not None else None

    if config.dry_run:
        url, params = FeaturesAdapter.build_namedplace_request(
            query=cleaned_query,
            bbox=parsed_bbox,
            limit=limit,
        )
        emit_dry_run(
            "search",
            method="GET",
            url=url,
            params=params,
            source=FEATURES_IGN_HOST,
            attribution=default_attribution(),
            config=config,
        )
        return

    with make_http_client(config) as client:
        results, resp = FeaturesAdapter(client).search_toponyms(
            query=cleaned_query,
            bbox=parsed_bbox,
            limit=limit,
        )

    if not results:
        raise NoDataError(
            "No se encontraron topónimos con los criterios indicados.",
            hint="El Nomenclátor usa coincidencia exacta en 'etiqueta='; prueba con --bbox.",
        )

    env = build_envelope(
        "search",
        [r.to_dict() for r in results],
        source=FEATURES_IGN_HOST,
        attribution=default_attribution(),
        elapsed_ms=resp.elapsed_ms,
        cached=resp.cached,
        retrieved_at=resp.retrieved_at or None,
        crs="EPSG:4326",
        request=resp.provenance_dict() if config.provenance else None,
    )
    emit_success(env, config.format)
