# SPDX-License-Identifier: MIT
"""Offline contract tests for FeaturesAdapter against trimmed real fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from ign_cli.adapters.features import FeaturesAdapter
from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.geo import parse_bbox
from ign_cli.http import HttpClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _load_fixture(name: str) -> object:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _make_client(handler: object, tmp_path: Path) -> HttpClient:
    cfg = Config(no_cache=True, cache_dir=tmp_path, retries=1)
    cache = DiskCache(tmp_path, enabled=False)
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return HttpClient(cfg, cache=cache, transport=transport, sleep_fn=lambda _: None)


def test_admin_units_uses_skip_geometry_by_default_and_filters_level(tmp_path: Path) -> None:
    fixture = _load_fixture("2026-12-17_adminunit_almeria_skipgeom.json")
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(200, json=fixture)

    with _make_client(handler, tmp_path) as client:
        units, _ = FeaturesAdapter(client).get_admin_units(name="Almería", level="municipio")

    assert seen_params[0]["skipGeometry"] == "true"
    assert seen_params[0]["nameunit"] == "Almería"
    assert len(units) == 1
    assert units[0].level == "Municipio"
    assert units[0].national_code == "34010404013"
    assert "geometry" not in units[0].to_dict()


def test_admin_units_with_geometry_omits_skip_geometry_and_caps_limit(tmp_path: Path) -> None:
    fixture = _load_fixture("2026-12-17_adminunit_almeria_geom.json")
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(200, json=fixture)

    with _make_client(handler, tmp_path) as client:
        units, _ = FeaturesAdapter(client).get_admin_units(
            name="Almería", include_geometry=True, max_features=20
        )

    assert "skipGeometry" not in seen_params[0]
    assert int(seen_params[0]["limit"]) <= 5
    assert len(units) == 1
    assert units[0].geometry is not None
    assert units[0].geometry["type"] == "MultiPolygon"
    assert units[0].bbox == [-2.5, 36.8, -2.4, 36.9]


def test_admin_units_pagination_follows_next_link(tmp_path: Path) -> None:
    page1 = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": 1,
                "geometry": None,
                "properties": {"nameunit": "Almería", "nationallevelname": "Municipio"},
            }
        ],
        "links": [
            {
                "rel": "next",
                "href": "https://api-features.ign.es/collections/administrativeunit/items?offset=1&limit=1&f=json",
            }
        ],
    }
    page2 = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": 2,
                "geometry": None,
                "properties": {"nameunit": "Gádor", "nationallevelname": "Municipio"},
            }
        ],
        "links": [],
    }
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if "offset=1" in str(request.url):
            return httpx.Response(200, json=page2)
        return httpx.Response(200, json=page1)

    bbox = parse_bbox("-2.50,36.80,-2.42,36.88")
    with _make_client(handler, tmp_path) as client:
        units, _ = FeaturesAdapter(client).get_admin_units(bbox=bbox, max_features=2)

    assert calls[0] == 2
    assert [u.name for u in units] == ["Almería", "Gádor"]


def test_search_toponyms_uses_etiqueta_never_q(tmp_path: Path) -> None:
    fixture = _load_fixture("2026-12-17_namedplace_sierra_nevada.json")
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(200, json=fixture)

    with _make_client(handler, tmp_path) as client:
        results, _ = FeaturesAdapter(client).search_toponyms(query="Sierra Nevada", limit=5)

    assert seen_params[0]["etiqueta"] == "Sierra Nevada"
    assert "q" not in seen_params[0]
    assert len(results) == 2
    assert results[0].label == "Sierra Nevada"
    assert results[0].kind == "Montaña"
    assert results[1].ngbe_code == "2.1.9"


def test_admin_units_breaks_on_repeated_next_link(tmp_path: Path) -> None:
    loop_page = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": 1,
                "geometry": None,
                "properties": {"nameunit": "Almería", "nationallevelname": "Municipio"},
            }
        ],
        "links": [
            {
                "rel": "next",
                "href": "https://api-features.ign.es/collections/administrativeunit/items?offset=1",
            }
        ],
    }
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return httpx.Response(200, json=loop_page)

    with _make_client(handler, tmp_path) as client:
        units, _ = FeaturesAdapter(client).get_admin_units(name="Almería", max_features=10)
    assert calls[0] == 2
    assert len(units) == 2
