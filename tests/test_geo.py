# SPDX-License-Identifier: MIT
"""Unit tests for CRS normalization, BBox, lat/lon validation, and WKT builders."""

from __future__ import annotations

import pytest

from ign_cli.errors import ExitCode, UsageError
from ign_cli.geo import (
    crs_epsg_code,
    multipoint_wkt,
    normalize_crs,
    parse_bbox,
    parse_lat_lon_pair,
    point_wkt,
    validate_lat_lon,
    wms_130_bbox_order,
)


def test_normalize_crs_and_axis_order() -> None:
    assert normalize_crs(4326) == "EPSG:4326"
    assert normalize_crs("epsg:25830") == "EPSG:25830"
    assert normalize_crs("CRS84") == "CRS84"
    assert crs_epsg_code("EPSG:25830") == 25830

    assert wms_130_bbox_order("EPSG:4326") == "latlon"
    assert wms_130_bbox_order("EPSG:4258") == "latlon"
    assert wms_130_bbox_order("CRS84") == "lonlat"
    assert wms_130_bbox_order("EPSG:25830") == "lonlat"

    with pytest.raises(UsageError) as exc_info:
        normalize_crs("EPSG:abc")
    assert exc_info.value.exit_code == ExitCode.USAGE

    assert crs_epsg_code("CRS84") == 4326


def test_parse_bbox_and_wms_flip() -> None:
    bbox = parse_bbox("-2.50,36.80,-2.42,36.88", crs="EPSG:4326")
    assert bbox.to_ogc_param() == "-2.5,36.8,-2.42,36.88"
    assert bbox.to_wms_130() == "36.8,-2.5,36.88,-2.42"
    assert bbox.is_within_spain() is True

    utm_bbox = parse_bbox("439800,4474600,440000,4474800", crs="25830")
    assert utm_bbox.crs == "EPSG:25830"
    assert utm_bbox.to_wms_130() == "439800.0,4474600.0,440000.0,4474800.0"

    outside = parse_bbox("10.0,10.0,11.0,11.0")
    assert outside.is_within_spain() is False

    for bad in ("1,2,3", "-2.42,36.80,-2.50,36.88", "-200,36,-190,37", "a,b,c,d"):
        with pytest.raises(UsageError):
            parse_bbox(bad)


def test_validate_lat_lon_and_swapped_hint() -> None:
    assert validate_lat_lon(36.84, -2.46) == []

    warnings = validate_lat_lon(-2.46, 36.84)
    assert len(warnings) == 1
    assert "intercambiado" in warnings[0]

    assert parse_lat_lon_pair("37.0945,-3.3960") == (37.0945, -3.396)

    with pytest.raises(UsageError):
        validate_lat_lon(95.0, -2.46)

    with pytest.raises(UsageError):
        parse_lat_lon_pair("37.0945")


def test_wkt_builders() -> None:
    assert point_wkt(-2.46, 36.84) == "POINT(-2.46 36.84)"
    assert (
        multipoint_wkt([(-3.396, 37.0945), (-3.3661, 37.0558)])
        == "MULTIPOINT(-3.396 37.0945, -3.3661 37.0558)"
    )

    with pytest.raises(UsageError):
        multipoint_wkt([])

    with pytest.raises(UsageError):
        point_wkt(float("nan"), 36.84)
