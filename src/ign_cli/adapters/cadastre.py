# SPDX-License-Identifier: MIT
"""Read the public CP/BU INSPIRE WFS. Coordinates in EPSG:4326 arrive latitude first."""

from __future__ import annotations

import math
import re
from typing import Any
from xml.etree import ElementTree as ET

from ign_cli.adapters.features import _validate_polygon_rings
from ign_cli.errors import NoDataError, SchemaChangedError, UpstreamError, UsageError
from ign_cli.geo import BBox
from ign_cli.http import HttpClient, HttpResponse

HOST = "ovc.catastro.meh.es"
CREDIT = "Dirección General del Catastro · Cartografía catastral INSPIRE · https://www.catastro.hacienda.gob.es/webinspire/"
COVERAGE_HINT = "La DGC no cubre los catastros forales de Navarra y País Vasco."
GML = "{http://www.opengis.net/gml/3.2}"
Point = tuple[float, float]
Ring = list[list[float]]
Polygon = list[Ring]


def parcel_reference(value: str) -> str:
    ref = value.strip()
    if not re.fullmatch(r"[a-zA-Z0-9]{14}(?:[a-zA-Z0-9]{6})?", ref):
        raise UsageError("La referencia catastral debe tener 14 o 20 caracteres alfanuméricos.")
    return ref[:14].upper()


def request(buildings: bool, ref: str | None, area: BBox | None) -> tuple[str, dict[str, str]]:
    service = "BU" if buildings else "CP"
    params = dict(service="WFS", version="2.0.0", request="GetFeature", srsname="EPSG::4326")
    if ref:
        params.update(
            STOREDQUERY_ID="GetBuildingByParcel" if buildings else "GetParcel", refcat=ref
        )
    elif area:
        params.update(
            typenames="bu:Building" if buildings else "cp:CadastralParcel",
            bbox=area.to_wms_130() + ",EPSG::4326",
        )
    else:
        raise UsageError("Falta la referencia o el área.")
    return f"https://{HOST}/INSPIRE/wfs{service}.aspx", params


def _ring(node: ET.Element, outer: bool) -> Ring:
    lists = node.findall(f"{GML}LinearRing/{GML}posList")
    if len(lists) != 1 or lists[0].get("srsDimension", "2") != "2":
        raise SchemaChangedError("Se esperaba un anillo GML bidimensional.")
    values = (lists[0].text or "").split()
    if (
        len(values) % 2
        or len(values) < 8
        or lists[0].get("count", str(len(values) // 2)) != str(len(values) // 2)
    ):
        raise SchemaChangedError("Longitud incorrecta de posList en Catastro.")
    try:
        ring = [[float(values[i + 1]), float(values[i])] for i in range(0, len(values), 2)]
    except ValueError as exc:
        raise SchemaChangedError("Coordenadas GML no numéricas.") from exc
    if not all(-180 <= x <= 180 and -90 <= y <= 90 for x, y in ring):
        raise SchemaChangedError("Coordenadas de Catastro fuera de rango.")
    if ring[0] != ring[-1]:
        raise SchemaChangedError("Anillo catastral abierto.")
    x0, y0 = ring[0]
    signed = math.fsum(
        (x - x0) * (v - y0) - (y - y0) * (u - x0)
        for (x, y), (u, v) in zip(ring, ring[1:], strict=False)
    )
    if signed == 0:
        raise SchemaChangedError("Anillo catastral degenerado.")
    if (signed > 0) != outer:
        ring.reverse()
    return ring


def _polygons(feature: ET.Element) -> list[Polygon]:
    polygons = []
    for surface in feature.iter(GML + "Surface"):
        if surface.get("srsName") not in {
            "urn:ogc:def:crs:EPSG::4326",
            "http://www.opengis.net/def/crs/EPSG/0/4326",
            "EPSG::4326",
        }:
            raise SchemaChangedError("El CRS de Catastro no es EPSG:4326.")
        patches = surface.findall(f"{GML}patches/{GML}PolygonPatch")
        if not patches:
            raise SchemaChangedError("Superficie catastral sin polígonos.")
        for patch in patches:
            exterior = patch.findall(GML + "exterior")
            if len(exterior) != 1:
                raise SchemaChangedError("Exterior GML inválido.")
            polygons.append(
                [
                    _ring(exterior[0], True),
                    *[_ring(e, False) for e in patch.findall(GML + "interior")],
                ]
            )
    if not polygons:
        raise SchemaChangedError("Falta la superficie catastral.")
    return polygons


def _relation(point: Point, ring: Ring) -> str:
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
        if (
            abs(cross) <= 1e-12 * max(abs(y2 - y1), abs(x2 - x1))
            and min(x1, x2) <= x <= max(x1, x2)
            and min(y1, y2) <= y <= max(y1, y2)
        ):
            return "boundary"
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return "inside" if inside else "outside"


def relation(point: Point, polygons: list[Polygon]) -> str:
    for poly in polygons:
        outer = _relation(point, poly[0])
        if outer == "boundary":
            return outer
        if outer == "inside":
            holes = {_relation(point, hole) for hole in poly[1:]}
            if "boundary" in holes:
                return "boundary"
            if "inside" not in holes:
                return "inside"
    return "outside"


def _area(node: ET.Element | None) -> float | None:
    if node is None or not node.text:
        return None
    try:
        area = float(node.text)
    except ValueError as exc:
        raise SchemaChangedError("Superficie catastral no numérica.") from exc
    if not math.isfinite(area) or area < 0 or node.get("uom") != "m2":
        raise SchemaChangedError("Superficie catastral inválida o en unidades desconocidas.")
    return area


def parse(
    root: ET.Element, buildings: bool, ref: str | None, point: Point | None
) -> list[dict[str, Any]]:
    if root.tag.split("}")[-1] != "FeatureCollection":
        raise SchemaChangedError("Catastro no devolvió una FeatureCollection.")
    expected = "Building" if buildings else "CadastralParcel"
    rows = []
    members = [e for e in root if e.tag.split("}")[-1] in {"member", "featureMember"}]
    if root.get("numberReturned", str(len(members))) != str(len(members)):
        raise SchemaChangedError("Número de entidades catastrales distinto del declarado.")
    if not members and (
        root.get("numberMatched", "0") not in ("0", "unknown")
        or any(e.tag.split("}")[-1] != "boundedBy" for e in root)
    ):
        raise SchemaChangedError("Colección catastral sin miembros reconocibles.")
    for member in members:
        if len(member) != 1 or member[0].tag.split("}")[-1] != expected:
            raise SchemaChangedError("Tipo de entidad catastral inesperado.")
        feature = member[0]
        reference = feature.findtext(
            ".//{*}reference" if buildings else "{*}nationalCadastralReference", ""
        ).strip()
        if not re.fullmatch("[0-9A-Z]{14}", reference) or (ref and ref != reference):
            raise SchemaChangedError("Referencia catastral de respuesta inválida o distinta.")
        polygons = _polygons(feature)
        geom = (
            dict(type="Polygon", coordinates=polygons[0])
            if len(polygons) == 1
            else dict(type="MultiPolygon", coordinates=polygons)
        )
        bbox = _validate_polygon_rings(geom)
        row: dict[str, Any] = dict(ref=reference, bbox=bbox, geometry=geom)
        if point:
            status = relation(point, polygons)
            if status == "outside":
                continue
            row["point_relation"] = status
        if buildings:
            floors = feature.findtext(".//{*}numberOfFloorsAboveGround", "").strip()
            if floors and not re.fullmatch(r"[0-9]{1,4}", floors):
                raise SchemaChangedError("Número de plantas inválido.")
            gross = None
            for official in feature.findall(".//{*}OfficialArea"):
                if official.findtext("{*}officialAreaReference") == "grossFloorArea":
                    gross = _area(official.find("{*}value"))
            row.update(
                floors_above_ground=int(floors) if floors else None,
                current_use=feature.findtext(".//{*}currentUse") or None,
                gross_floor_area_m2=gross,
            )
        else:
            row["parcel_area_m2"] = _area(feature.find("{*}areaValue"))
        rows.append(row)
    if not rows:
        raise NoDataError(
            "Sin entidades catastrales coincidentes en la consulta.", hint=COVERAGE_HINT
        )
    return rows


def fetch(
    client: HttpClient, buildings: bool, ref: str | None, area: BBox | None, point: Point | None
) -> tuple[list[dict[str, Any]], HttpResponse]:
    url, params = request(buildings, ref, area)
    try:
        root, response = client.get_xml(url, params=params)
    except UpstreamError as exc:
        detail = (exc.detail or "").casefold()
        if detail in {
            "no records founded for bbox and srs provided",
            "no records found for bbox and srs provided",
        }:
            raise NoDataError(
                "Sin datos para esta zona en el Catastro estatal.", hint=COVERAGE_HINT
            ) from exc
        if "no se ha encontrado la parcela" in detail:
            raise NoDataError("No se encontró la parcela en Catastro.") from exc
        raise
    return parse(root, buildings, ref, point), response
