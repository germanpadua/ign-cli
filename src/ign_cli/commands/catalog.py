# SPDX-License-Identifier: MIT
"""CartoCiudad and CORINE queries."""

from typing import Any

import click

from ign_cli.adapters.features import _parse_lon_lat, _validate_polygon_rings
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, SchemaChangedError, UsageError
from ign_cli.geo import parse_bbox, validate_lat_lon
from ign_cli.output import build_envelope, emit_success

CARTO = "www.cartociudad.es"
CLC = "api-features.idee.es"
GEOCODER = f"https://{CARTO}/geocoder/api/geocoder/"


def addresses(data: Any, multiple: bool) -> list[dict[str, Any]]:
    if data is None or data == {} or data == []:
        return []
    entries = data if multiple else [data]
    if not isinstance(entries, list):
        raise SchemaChangedError("Se esperaba una lista de candidatos.")
    rows = []
    for item in entries:
        if not isinstance(item, dict):
            raise SchemaChangedError("Respuesta de CartoCiudad inválida.")
        if not item.get("id") and item.get("stateMsg"):
            raise NoDataError("CartoCiudad no ha localizado la dirección.")
        if not item.get("type") or not item.get("id"):
            raise SchemaChangedError("Falta el identificador o tipo de CartoCiudad.")
        lon, lat = _parse_lon_lat([item.get("lng"), item.get("lat")], "CartoCiudad")
        row = {
            key: item.get(key)
            for key in ("id", "type", "address", "muni", "province", "postalCode", "portalNumber")
        }
        if lon == lat == 0:
            if not multiple:
                raise NoDataError("CartoCiudad no devolvió coordenadas.")
            row.update(lat=None, lon=None, status="unresolved")
        else:
            row.update(lat=lat, lon=lon, status="ok")
        rows.append(row)
    return rows


def resolved_address(raw: Any) -> dict[str, Any]:
    matches = addresses(raw, False)
    if not matches:
        raise NoDataError("CartoCiudad no encontró el lugar.")
    return matches[0]


def units(data: Any, geometry: bool) -> list[dict[str, Any]]:
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise SchemaChangedError("Colección CORINE inválida.")
    rows = []
    for f in data["features"]:
        props = f.get("properties") if isinstance(f, dict) else None
        if not isinstance(props, dict) or props.get("inspireid_namespace") != "ES.SCNE.CLC":
            raise SchemaChangedError("La entidad no pertenece a CORINE.")
        uri = props.get("landcoverobservation_class")
        if not isinstance(uri, str) or not uri.rstrip("/").split("/")[-1]:
            raise SchemaChangedError("Clase CORINE inválida.")
        row = dict(
            id=f.get("id"),
            class_uri=uri,
            code=uri.rstrip("/").split("/")[-1],
            date=props.get("landcoverobservation_observationdate"),
            version=props.get("inspireid_versionid"),
        )
        if geometry:
            geom = f.get("geometry")
            if not isinstance(geom, dict):
                raise SchemaChangedError("Falta la geometría CORINE.")
            _validate_polygon_rings(geom)
            row["geometry"] = geom
        rows.append(row)
    return rows


def query(
    config: Config, command: str, endpoint: str, params: dict[str, Any], geometry: bool = False
) -> None:
    if config.crs not in ("EPSG:4326", "CRS84"):
        raise UsageError("Este comando requiere EPSG:4326 o CRS84.")
    land = command == "landcover"
    host = CLC if land else CARTO
    url = f"https://{host}/" + (
        "collections/landcoverunit/items" if land else "geocoder/api/geocoder/" + endpoint
    )
    credit = ("CORINE Land Cover " if land else "CartoCiudad ") + default_attribution()
    if config.dry_run:
        emit_dry_run(
            command,
            method="GET",
            url=url,
            params=params,
            source=host,
            attribution=credit,
            config=config,
        )
        return
    with make_http_client(config) as client:
        data, resp = client.get_json(url, params=params)
    rows = units(data, geometry) if land else addresses(data, endpoint == "candidates")
    if not rows:
        raise NoDataError("Sin resultados para la consulta.")
    emit_success(
        build_envelope(
            command,
            rows[: params.get("limit", 1)],
            source=host,
            attribution=credit,
            elapsed_ms=resp.elapsed_ms,
            retrieved_at=resp.retrieved_at or None,
            crs="EPSG:4326",
            request=resp.provenance_dict() if config.provenance else None,
        ),
        config.format,
    )


@click.command("geocode")
@click.argument("address")
@click.option(
    "--limit", type=click.IntRange(1, 20), default=1, help="Con más de uno, lista candidatos."
)
@click.option("--id", "identifier", help="ID de un candidato.")
@click.option("--type", "kind", help="Tipo de un candidato.")
@common_options
def geocode_cmd(
    config: Config, address: str, limit: int, identifier: str | None, kind: str | None
) -> None:
    """Busca una dirección en CartoCiudad."""
    if not address.strip() or bool(identifier) != bool(kind) or (identifier and limit != 1):
        raise UsageError("Indica una dirección y opcionalmente --id y --type sin --limit.")
    params: dict[str, Any] = {"q": address.strip()}
    if identifier:
        params.update(id=identifier, type=kind)
    if limit > 1:
        params["limit"] = limit
    query(config, "geocode", "find" if limit == 1 else "candidates", params)


@click.command("reverse")
@click.option("--lat", type=float, required=True)
@click.option("--lon", type=float, required=True)
@common_options
def reverse_cmd(config: Config, lat: float, lon: float) -> None:
    """Localiza una dirección próxima a un punto en CartoCiudad."""
    validate_lat_lon(lat, lon)
    query(config, "reverse", "reverseGeocode", dict(lon=lon, lat=lat))


@click.command("landcover")
@click.option("--bbox", required=True)
@click.option("--limit", type=click.IntRange(1, 50), default=10)
@click.option("--geometry", is_flag=True)
@common_options
def landcover_cmd(config: Config, bbox: str, limit: int, geometry: bool) -> None:
    """Lista unidades CORINE y sus clases oficiales en una zona."""
    query(
        config,
        "landcover",
        "",
        dict(limit=limit, bbox=parse_bbox(bbox).to_ogc_param(), f="json"),
        geometry,
    )
