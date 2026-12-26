# SPDX-License-Identifier: MIT
"""CartoCiudad geocoding and SIOSE AR (CODIIGE) land cover queries."""

import json
from pathlib import Path
from typing import Any

import click

from ign_cli.adapters.cadastre import relation
from ign_cli.adapters.features import _parse_lon_lat, _validate_polygon_rings
from ign_cli.adapters.timeline import around
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, SchemaChangedError, UsageError
from ign_cli.geo import parse_bbox, validate_lat_lon
from ign_cli.output import build_envelope, emit_success, write_atomic_bytes

CARTO = "www.cartociudad.es"
CLC = "api-features.idee.es"
GEOCODER = f"https://{CARTO}/geocoder/api/geocoder/"
SIOSE_CREDIT = "sioseAR 2016-2018 CC-BY 4.0 scne.es"
CODIIGE_LABELS: dict[str, str] = {
    "111": "Casco",
    "112": "Ensanche",
    "113": "Discontinuo",
    "114": "Zona verde urbana",
    "121": "Instalación agrícola y/o ganadera",
    "122": "Instalación forestal",
    "123": "Extracción minera",
    "130": "Industrial",
    "140": "Servicio dotacional",
    "150": "Asentamiento agrícola y huerta",
    "161": "Red viaria o ferroviaria",
    "162": "Puerto",
    "163": "Aeropuerto",
    "171": "Infraestructura de suministro",
    "172": "Infraestructura de residuos",
    "210": "Cultivo herbáceo",
    "220": "Invernadero",
    "231": "Frutal cítrico",
    "232": "Frutal no cítrico",
    "233": "Viñedo",
    "234": "Olivar",
    "235": "Otros cultivos leñosos",
    "236": "Combinación de cultivos leñosos",
    "240": "Prado",
    "250": "Combinación de cultivos",
    "260": "Combinación de cultivos con vegetación",
    "311": "Bosque de frondosas",
    "312": "Bosque de coníferas",
    "313": "Bosque mixto",
    "320": "Pastizal o herbazal",
    "330": "Matorral",
    "340": "Combinación de vegetación",
    "351": "Playa, duna o arenal",
    "352": "Roquedo",
    "353": "Temporalmente desarbolado por incendios",
    "354": "Suelo desnudo",
    "411": "Zona húmeda o pantanosa",
    "412": "Turbera",
    "413": "Marisma",
    "414": "Salina",
    "511": "Curso de agua",
    "512": "Lago o laguna",
    "513": "Embalse",
    "514": "Lámina de agua artificial",
    "515": "Mar",
    "516": "Glaciar y/o nieve perpetua",
    "999": "Desconocido",
}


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


def units(
    data: Any, geometry: bool, *, point: tuple[float, float] | None = None
) -> list[dict[str, Any]]:
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise SchemaChangedError("Colección de cubierta terrestre inválida.")
    rows = []
    for f in data["features"]:
        props = f.get("properties") if isinstance(f, dict) else None
        if not isinstance(props, dict) or props.get("inspireid_namespace") not in {
            "ES.SCNE.CLC",
            "ES.SCNE.SIOSE",
        }:
            raise SchemaChangedError(
                "La entidad no pertenece a la colección de cubierta terrestre."
            )
        uri = props.get("landcoverobservation_class")
        if not isinstance(uri, str) or not uri.rstrip("/").split("/")[-1]:
            raise SchemaChangedError("Clase CODIIGE inválida.")
        code = uri.rstrip("/").split("/")[-1]
        row: dict[str, Any] = dict(
            id=f.get("id"),
            code=code,
            label=CODIIGE_LABELS.get(code),
            class_uri=uri,
            date=props.get("landcoverobservation_observationdate"),
            version=props.get("inspireid_versionid"),
        )
        if geometry or point is not None:
            geom = f.get("geometry")
            if not isinstance(geom, dict):
                raise SchemaChangedError("Falta la geometría de cubierta terrestre.")
            _validate_polygon_rings(geom)
            if point is not None:
                polygons = (
                    [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
                )
                status = relation(point, polygons)
                if status == "outside":
                    continue
                row["point_relation"] = status
            if geometry:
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
@click.option("--bbox", help="Rectángulo minlon,minlat,maxlon,maxlat en WGS84.")
@click.option("--lat", type=float, help="Latitud WGS84 para consulta puntual.")
@click.option("--lon", type=float, help="Longitud WGS84 para consulta puntual.")
@click.option("--limit", type=click.IntRange(1, 50), default=10, show_default=True)
@click.option("--geometry", is_flag=True, help="Incluye el polígono GeoJSON.")
@click.option("--out", type=click.Path(path_type=Path, dir_okay=False), help="Guarda GeoJSON.")
@click.option("--force", is_flag=True, help="Sobrescribe --out si ya existe.")
@common_options
def landcover_cmd(
    config: Config,
    bbox: str | None,
    lat: float | None,
    lon: float | None,
    limit: int,
    geometry: bool,
    out: Path | None,
    force: bool,
) -> None:
    """Lista unidades SIOSE AR (clases CODIIGE) por punto o zona."""
    if config.crs not in ("EPSG:4326", "CRS84"):
        raise UsageError("Este comando requiere EPSG:4326 o CRS84.")
    if sum((bbox is not None, lat is not None or lon is not None)) != 1 or (
        lat is None
    ) != (lon is None):
        raise UsageError("Indica --bbox o el par --lat y --lon.")
    if (force and not out) or (out and out.exists() and not force and not config.dry_run):
        raise UsageError("Usa --out y añade --force para sobrescribir el fichero.")
    if bbox is not None:
        area = parse_bbox(bbox)
        point: tuple[float, float] | None = None
    else:
        assert lat is not None and lon is not None
        validate_lat_lon(lat, lon)
        area = around(lat, lon, 2)
        point = (lon, lat)
    need_geom = geometry or out is not None or point is not None
    upstream_limit = max(limit, 15) if point is not None else limit
    params: dict[str, Any] = dict(limit=upstream_limit, bbox=area.to_ogc_param(), f="json")
    if not need_geom:
        params["skipGeometry"] = "true"
    url = f"https://{CLC}/collections/landcoverunit/items"
    if config.dry_run:
        emit_dry_run(
            "landcover",
            method="GET",
            url=url,
            params=params,
            source=CLC,
            attribution=SIOSE_CREDIT,
            config=config,
        )
        return
    with make_http_client(config) as client:
        data, resp = client.get_json(url, params=params)
    rows = units(data, geometry or out is not None, point=point)
    if not rows:
        raise NoDataError("Sin unidades de cubierta terrestre para la consulta.")
    matched = len(rows)
    rows = rows[:limit]
    warnings: list[str] = []
    if matched > limit:
        warnings.append("Resultados limitados localmente por --limit.")
    if any(row.get("point_relation") == "boundary" for row in rows):
        warnings.append("Punto sobre un borde. Puede corresponder a varias cubiertas.")
    stats: dict[str, Any] = dict(matched=matched, returned=len(rows))
    if out is not None:
        collection = dict(
            type="FeatureCollection",
            attribution=SIOSE_CREDIT,
            features=[
                dict(
                    type="Feature",
                    geometry=row["geometry"],
                    properties={k: v for k, v in row.items() if k != "geometry"},
                )
                for row in rows
            ],
        )
        content = json.dumps(
            collection, allow_nan=False, ensure_ascii=False, separators=(",", ":")
        ).encode()
        stats.update(file=str(out), bytes=write_atomic_bytes(out, content, force=force))
    emit_success(
        build_envelope(
            "landcover",
            rows,
            source=CLC,
            attribution=SIOSE_CREDIT,
            elapsed_ms=resp.elapsed_ms,
            retrieved_at=resp.retrieved_at or None,
            crs="EPSG:4326",
            stats=stats,
            warnings=warnings or None,
            request=resp.provenance_dict() if config.provenance else None,
        ),
        config.format,
    )
