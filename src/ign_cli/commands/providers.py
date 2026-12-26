# SPDX-License-Identifier: MIT
"""Inspect WMS capabilities without trusting advertised third-party URLs."""

from typing import Any

import click

from ign_cli.adapters.imagery import PROVIDERS
from ign_cli.adapters.maps import MapsAdapter
from ign_cli.adapters.providers import describe, snapshot, store_snapshot
from ign_cli.adapters.timeline import interval, local_layers, metadata
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import make_http_client
from ign_cli.config import Config
from ign_cli.errors import SchemaChangedError, UsageError
from ign_cli.http import HttpResponse
from ign_cli.output import build_envelope, emit_success, now_iso


def inspect_catalog(config: Config, key: str) -> tuple[list[dict[str, Any]], HttpResponse]:
    service = PROVIDERS[key]
    rows = []
    responses: list[HttpResponse] = []
    with make_http_client(config) as client:
        endpoints = [(year, url, expected) for year, (url, expected, _) in service.series.items()]
        for year, url, expected in endpoints or [("", service.url, "")]:
            if responses:
                client._sleep(config.pause_s)
            layers, response = MapsAdapter(client).list_historic_layers(
                url, service.prefixes, fresh=True
            )
            responses.append(response.without_body())
            if expected:
                layers = [r for r in layers if r["layer"] == expected]
            if not layers or (
                service.default_layer
                and not any(row["layer"] == service.default_layer for row in layers)
            ):
                raise SchemaChangedError(f"Faltan capas esperadas en {key} {year}.")
            for row in layers:
                if not expected and service.resolve(row["layer"]) != (url, row["layer"]):
                    raise SchemaChangedError(f"Identificador WMS ambiguo en {key}.")
                if expected:
                    if "extent" not in row:
                        raise SchemaChangedError(f"Falta la extensión de {year}.")
                    row.update(wms_layer=expected, layer=year, year=int(year))
                row.update(url=url, attribution=service.credit)
                first, last = interval(key, row)
                row.update(metadata(key, row))
                row.update(
                    start_year=first,
                    end_year=last,
                    metadata_source="WMS",
                    resolution_source="layer_text" if row.get("resolution_cm") else None,
                    retrieved_at=response.retrieved_at or now_iso(),
                )
                rows.append(row)
    return rows, HttpResponse.aggregate(responses)


def changes(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, list[str]]:
    def index(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        return {r["layer"]: {k: v for k, v in r.items() if k != "retrieved_at"} for r in rows}

    old, new = index(before), index(after)
    return dict(
        added=sorted(new.keys() - old.keys()),
        removed=sorted(old.keys() - new.keys()),
        changed=sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
    )


@click.command("providers")
@click.argument("action", type=click.Choice(["list", "info", "check", "refresh"]))
@click.argument("provider", type=click.Choice(list(PROVIDERS)), required=False)
@common_options
def providers_cmd(config: Config, action: str, provider: str | None) -> None:
    """Lista proveedores, muestra una ficha o valida y actualiza un catálogo WMS."""
    if action == "list":
        if provider:
            raise UsageError("Usa providers info para un proveedor concreto.")
        emit_success(
            build_envelope(
                "providers",
                [describe(k) for k in PROVIDERS],
                source="ign-cli",
                attribution="Catálogo de proveedores WMS",
            ),
            config.format,
        )
        return
    if not provider:
        raise UsageError("Indica el proveedor. Consulta ign providers list.")
    service = PROVIDERS[provider]
    item = describe(provider)
    item["action"] = action
    previous = snapshot(config, provider, expired=True)
    response = None
    cached = False
    retrieved = None
    if action == "info":
        if previous:
            cached = True
            retrieved = previous["retrieved_at"]
        item.update(
            snapshot_at=previous["retrieved_at"] if previous else None,
            layers=previous["layers"] if previous else local_layers(provider, None),
            snapshot_current=bool(snapshot(config, provider)),
        )
    elif config.dry_run:
        item.update(
            dry_run=True,
            method="GET",
            request="GetCapabilities",
            urls=[v[0] for v in service.series.values()] or [service.url],
            write=action == "refresh",
        )
    else:
        if action == "refresh" and config.no_cache:
            raise UsageError(
                "refresh necesita caché. Usa providers check para validar sin guardar."
            )
        rows, response = inspect_catalog(config, provider)
        date = response.retrieved_at or now_iso()
        unknown = [r["layer"] for r in rows if "extent" not in r]
        if len(unknown) == len(rows):
            raise SchemaChangedError("No hay extensiones geográficas válidas.")
        item.update(
            unknown_extents=unknown,
            layer_count=len(rows),
            changes=changes(previous["layers"], rows) if previous else None,
            saved=action == "refresh",
            checked_at=date,
        )
        if action == "refresh":
            store_snapshot(config, provider, rows, date)
    emit_success(
        build_envelope(
            "providers",
            [item],
            source=service.host,
            attribution=service.credit,
            elapsed_ms=response.elapsed_ms if response else 0,
            cached=cached,
            retrieved_at=response.retrieved_at if response else retrieved,
            request=response.provenance_dict() if response and config.provenance else None,
        ),
        config.format,
    )
