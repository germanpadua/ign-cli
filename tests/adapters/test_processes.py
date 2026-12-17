# SPDX-License-Identifier: MIT
"""Offline contract tests for ProcessesAdapter against trimmed real fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from ign_cli.adapters.processes import ProcessesAdapter
from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UpstreamError
from ign_cli.geo import parse_bbox
from ign_cli.http import HttpClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _load_fixture(name: str) -> object:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _make_client(handler: object, tmp_path: Path) -> HttpClient:
    cfg = Config(no_cache=True, cache_dir=tmp_path, retries=2)
    cache = DiskCache(tmp_path, enabled=False)
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return HttpClient(cfg, cache=cache, transport=transport, sleep_fn=lambda _: None)


def test_get_elevation_single_and_ooc(tmp_path: Path) -> None:
    almeria_json = _load_fixture("2026-12-17_get_elevation_almeria.json")
    ooc_json = _load_fixture("2026-12-17_get_elevation_ooc.json")

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["inputs"]["formato"] == "wkt"
        assert "withCoord" not in body["inputs"]
        if body["inputs"]["geom"] in ("POINT(0 0)", "POINT(0.0 0.0)"):
            return httpx.Response(200, json=ooc_json)
        assert body["inputs"]["geom"] == "POINT(-2.46 36.84)"
        return httpx.Response(200, json=almeria_json)

    with _make_client(handler, tmp_path) as client:
        adapter = ProcessesAdapter(client)
        pts, _ = adapter.get_elevation([(36.84, -2.46)])
        assert len(pts) == 1
        assert pts[0].status == "ok"
        assert pts[0].elevation_m == pytest.approx(17.26099968, abs=1e-4)

        ooc, _ = adapter.get_elevation([(0.0, 0.0)])
        assert len(ooc) == 1
        assert ooc[0].status == "out_of_coverage"
        assert ooc[0].elevation_m is None


def test_get_elevation_multipoint_and_remote_disconnect_retry(tmp_path: Path) -> None:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            raise httpx.RemoteProtocolError("Server disconnected")
        body = json.loads(request.content)
        assert body["inputs"]["geom"] == "MULTIPOINT(-2.46 36.84, -2.45 36.85)"
        return httpx.Response(
            200,
            json={"id": "GetElevacion", "values": [[-2.46, 36.84, 17.26], [-2.45, 36.85, -9999]]},
        )

    with _make_client(handler, tmp_path) as client:
        pts, _ = ProcessesAdapter(client).get_elevation([(36.84, -2.46), (36.85, -2.45)])
    assert calls[0] == 2
    assert pts[0].status == "ok"
    assert pts[1].status == "out_of_coverage"


def test_get_elevation_http_200_invalid_parameter(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"code": "InvalidParameterValue", "description": "Error updating job"},
        )

    with _make_client(handler, tmp_path) as client, pytest.raises(UpstreamError) as exc_info:
        ProcessesAdapter(client).get_elevation([(36.84, -2.46)])
    assert exc_info.value.exit_code == 5


def test_get_elevation_stats(tmp_path: Path) -> None:
    stats_json = _load_fixture("2026-12-17_simplified_statistics_almeria.json")

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["inputs"]["bbox"] == [-2.47, 36.83, -2.45, 36.85]
        return httpx.Response(200, json=stats_json)

    bbox = parse_bbox("-2.47,36.83,-2.45,36.85")
    with _make_client(handler, tmp_path) as client:
        stats, _ = ProcessesAdapter(client).get_elevation_stats(bbox)
    assert stats.to_dict()["min_m"] == -0.27
    assert stats.to_dict()["max_m"] == 95.53


def test_get_elevation_stats_out_of_coverage_maps_to_no_data(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "SimplifiedStatistics",
                "values": {"error": "zero-size array to reduction operation minimum"},
            },
        )

    bbox = parse_bbox("-9.5,40.0,-9.0,41.0")
    with _make_client(handler, tmp_path) as client, pytest.raises(NoDataError) as exc_info:
        ProcessesAdapter(client).get_elevation_stats(bbox)
    assert exc_info.value.exit_code == 3


def test_get_elevation_profile_multipoint_and_short_segment(tmp_path: Path) -> None:
    profile_json = _load_fixture("2026-12-17_elevation_profile_sierra_nevada.json")

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["inputs"]["geom"].startswith("MULTIPOINT(")
        assert ", " in body["inputs"]["geom"]
        if body["inputs"]["distance"] == 5:
            return httpx.Response(
                200,
                json={
                    "id": "ElevationProfile",
                    "crs": 4326,
                    "values": [[-3.396, 37.0945, 2215.4], [-3.392, 37.0945, 2220.0]],
                    "distancias_sub": [354.0],
                },
            )
        return httpx.Response(200, json=profile_json)

    with _make_client(handler, tmp_path) as client:
        adapter = ProcessesAdapter(client)
        pts, stats, _ = adapter.get_elevation_profile(
            (37.0945, -3.396), (37.0558, -3.3661), distance_m=100
        )
        assert len(pts) == 5
        assert pts[0].dist_m == 0.0
        assert pts[1].dist_m == 99.0
        assert pts[-1].dist_m == 396.0
        assert stats["total_distance_m"] == 396.0
        assert stats["elevation_gain_m"] == pytest.approx(1165.95, abs=0.05)

        short_pts, short_stats, _ = adapter.get_elevation_profile(
            (37.0945, -3.396), (37.0945, -3.392), distance_m=5
        )
        assert len(short_pts) == 2
        assert short_stats["total_distance_m"] == 354.0


def test_profile_deduplicates_identical_endpoint(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "ElevationProfile",
                "crs": 4326,
                "values": [
                    [-3.396, 37.0945, 2215.4],
                    [-3.3661, 37.0558, 3381.35],
                    [-3.3661, 37.0558, 3381.35],
                ],
                "distancias_sub": [5051.3, 5051.3],
            },
        )

    with _make_client(handler, tmp_path) as client:
        pts, stats, _ = ProcessesAdapter(client).get_elevation_profile(
            (37.0945, -3.396), (37.0558, -3.3661), distance_m=5000
        )
    assert len(pts) == 2
    assert stats["total_distance_m"] == 5051.3


def test_transform_point_flat_array(tmp_path: Path) -> None:
    tx_json = _load_fixture("2026-12-17_transform_4326_25830.json")

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["inputs"]["points"] == [-2.46, 36.84]
        assert body["inputs"]["source"] == 4326
        assert body["inputs"]["target"] == 25830
        return httpx.Response(200, json=tx_json)

    with _make_client(handler, tmp_path) as client:
        res, _ = ProcessesAdapter(client).transform_point(
            -2.46, 36.84, from_crs="4326", to_crs="25830"
        )
    assert res.from_crs == "EPSG:4326"
    assert res.to_crs == "EPSG:25830"
    assert res.to_dict()["x"] == 548147.764
    assert res.to_dict()["y"] == 4077259.332
