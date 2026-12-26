# SPDX-License-Identifier: MIT
"""Search historical imagery and build self-contained atlases."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import click

from ign_cli.adapters.imagery import PROVIDERS
from ign_cli.adapters.timeline import Survey, around, regional_providers
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import make_http_client
from ign_cli.commands.catalog import GEOCODER, resolved_address
from ign_cli.config import Config
from ign_cli.errors import IgnCliError, NoDataError, UsageError
from ign_cli.geo import BBox, parse_bbox, validate_lat_lon
from ign_cli.http import HttpResponse
from ign_cli.output import build_envelope, emit_success

F = TypeVar("F", bound=Callable[..., Any])


def location_options(f: F) -> F:
    for option in (
        click.option(
            "--provider",
            "providers",
            type=click.Choice(list(PROVIDERS)),
            multiple=True,
            help="Repetible. Por defecto PNOA y fuentes del centro.",
        ),
        click.option("--to", "end", type=click.IntRange(1800, 2099), help="Último año incluido."),
        click.option(
            "--from", "start", type=click.IntRange(1800, 2099), help="Primer año incluido."
        ),
        click.option(
            "--radius",
            type=click.IntRange(10, 50000),
            help="Distancia del centro al borde en metros. Por defecto 1000.",
        ),
        click.option("--bbox", help="Oeste,sur,este,norte en WGS84."),
        click.option("--lon", type=float),
        click.option("--lat", type=float),
        click.option("--place", help="Dirección o municipio para CartoCiudad."),
    ):
        f = option(f)
    return f


def choose(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Spread a bounded number of requests over dated layers, favoring distinct years."""
    if not limit:
        return []
    years: dict[int, dict[str, Any]] = {}

    def rank(row: dict[str, Any]) -> tuple[bool, bool, float]:
        return (
            row.get("coverage") != "candidate",
            row.get("band") == "infrared",
            row.get("resolution_cm") or float("inf"),
        )

    for row in sorted(rows, key=rank):
        if row["year"] is not None:
            years.setdefault(row["year"], row)
    choices = [years[y] for y in sorted(years)]
    if len(choices) <= limit:
        return choices
    if limit == 1:
        return choices[:1]
    return [choices[round(i * (len(choices) - 1) / (limit - 1))] for i in range(limit)]


def dimensions(area: BBox) -> tuple[int, int]:
    import math

    ratio = (
        (area.max_x - area.min_x)
        * math.cos(math.radians((area.max_y + area.min_y) / 2))
        / (area.max_y - area.min_y)
    )
    return max(1, round(960 * min(1, ratio))), max(1, round(960 * min(1, 1 / ratio)))


def run(
    config: Config,
    *,
    place: str | None,
    lat: float | None,
    lon: float | None,
    bbox: str | None,
    radius: int | None,
    providers: tuple[str, ...],
    start: int | None,
    end: int | None,
    budget: int,
    out: Path | None = None,
    force: bool = False,
    all_years: bool = False,
) -> None:
    command = "atlas" if out else "timeline"
    if config.crs not in ("EPSG:4326", "CRS84"):
        raise UsageError("Usa WGS84 para localizar el área.")
    if start and end and start > end:
        raise UsageError("--from no puede superar --to.")
    if out and not config.dry_run and out.exists() and not force:
        raise UsageError("El destino ya existe. Usa --force para sobrescribirlo.")
    if sum((place is not None, lat is not None or lon is not None, bbox is not None)) != 1:
        raise UsageError("Indica --place, --lat y --lon, o --bbox.")
    if (lat is None) != (lon is None) or (radius is not None and bbox is not None):
        raise UsageError("Usa ambas coordenadas y reserva --radius para puntos o lugares.")
    if place is not None and not place.strip():
        raise UsageError("--place no puede estar vacío.")
    area = parse_bbox(bbox) if bbox is not None else None
    if lat is not None and lon is not None:
        validate_lat_lon(lat, lon)
        area = around(lat, lon, radius or 1000)
    if area and not area.is_within_spain():
        raise NoDataError("Zona fuera de España.")
    providers = tuple(dict.fromkeys(providers))
    lookup = None
    params: dict[str, Any] = {}
    if place:
        lookup = "find"
        params = {"q": place.strip()}
    elif not providers and area:
        lookup = "reverseGeocode"
        params = dict(lat=(area.min_y + area.max_y) / 2, lon=(area.min_x + area.max_x) / 2)
    url = f"{GEOCODER}{lookup}"
    if config.dry_run:
        sources = [k for k in providers if not PROVIDERS[k].series]
        max_catalogs = len(sources) if providers else 3
        plan = dict(
            dry_run=True,
            location=dict(method="GET", url=url, params=params) if lookup else None,
            bbox=area.as_list() if area else None,
            radius_m=radius or 1000 if not bbox else None,
            providers=list(providers) or "auto",
            catalogs=[PROVIDERS[k].url for k in sources],
            max_catalog_requests=max_catalogs,
            all_years=all_years,
            max_images=None if all_years else budget,
            max_requests=None if all_years else int(bool(lookup)) + max_catalogs + budget,
            from_year=start,
            to_year=end,
        )
        emit_success(
            build_envelope(command, [plan], source="ign-cli", attribution="ign-cli MIT"),
            config.format,
        )
        return
    with make_http_client(config) as client:
        survey = Survey(client)
        location: dict[str, Any] = {}
        if lookup:
            survey.before_request()
            try:
                raw, response = client.get_json(url, params=params)
                survey.responses.append(response)
                location = resolved_address(raw)
                if place:
                    area = around(location["lat"], location["lon"], radius or 1000)
                if not providers:
                    providers = regional_providers(raw)
            except IgnCliError as exc:
                if place:
                    raise
                survey.warnings.append(f"CartoCiudad: {exc.code}. Se limita la búsqueda al PNOA.")
                providers = ("pnoa",)
        assert area is not None
        rows = survey.discover(providers, area, start, end)
        eligible = rows
        if budget and any(row["provider"] == "canarias" for row in rows):
            eligible = [row for row in rows if row["provider"] != "canarias"]
            survey.warnings.append(
                "GRAFCAN se excluye de la consulta múltiple. Usa ortho por vuelo."
            )
        selected = rows if all_years else choose(eligible, budget)
        if out:
            from ign_cli.atlas import publish

            label = place or " / ".join(f"{n:.5f}" for n in area.as_list())
            result = publish(
                survey, selected, area, *dimensions(area), label, out, force, all_years
            )
        else:
            for row in selected:
                survey.image(row, area, 128, 128)
    warnings = survey.warnings
    if not providers or (
        lookup and len(providers) == 1 and providers[0] == "pnoa" and not warnings
    ):
        warnings.append("Se ha consultado únicamente el PNOA.")
    stats = dict(
        bbox=area.as_list(),
        providers=list(providers),
        candidates=len(rows),
        snapshots=survey.snapshots,
        location=location or None,
        requests=survey.calls,
        images=sum("sample" in r for r in rows),
        sampled=sum(r.get("sample") == "image" for r in rows),
    )
    if out:
        rows = [result]
    else:
        warnings.append("Las extensiones y muestras no garantizan cobertura completa.")
    resp = HttpResponse.aggregate(survey.responses) if survey.responses else None
    credits = [PROVIDERS[k].credit for k in providers]
    if lookup:
        credits.append("CartoCiudad CC-BY 4.0 scne.es")
    emit_success(
        build_envelope(
            command,
            rows,
            source=", ".join(providers),
            attribution=" / ".join(dict.fromkeys(credits)),
            stats=stats,
            crs="EPSG:4326",
            warnings=warnings,
            elapsed_ms=resp.elapsed_ms if resp else 0,
            cached=resp.cached if resp else bool(survey.snapshots),
            retrieved_at=resp.retrieved_at if resp else None,
            request=resp.provenance_dict() if resp and config.provenance else None,
        ),
        config.format,
    )


@click.command("timeline")
@location_options
@click.option(
    "--probe",
    "budget",
    type=click.IntRange(0, 12),
    default=0,
    help="Máximo de miniaturas a comprobar (0..12).",
)
@common_options
def timeline_cmd(config: Config, **kwargs: Any) -> None:
    """Busca ortofotos por lugar y ordena las capas por fecha."""
    run(config, **kwargs)


@click.command("atlas")
@click.option(
    "--all-years",
    is_flag=True,
    help="Comprueba todas las capas permitidas. Conserva las alternativas distintas de cada año.",
)
@location_options
@click.option(
    "--limit",
    "budget",
    type=click.IntRange(1, 12),
    default=4,
    show_default=True,
    help="Máximo de imágenes solicitadas.",
)
@click.option("--out", type=click.Path(path_type=Path, dir_okay=False), required=True)
@click.option("--force", is_flag=True)
@common_options
def atlas_cmd(config: Config, **kwargs: Any) -> None:
    """Crea un atlas HTML autónomo con imágenes de distintas épocas."""
    if (
        kwargs["all_years"]
        and click.get_current_context().get_parameter_source("budget")
        == click.core.ParameterSource.COMMANDLINE
    ):
        raise UsageError("--all-years y --limit son incompatibles.")
    run(config, **kwargs)
