# SPDX-License-Identifier: MIT
"""Regression tests for Phase A (A1-A4) and Phase B (B1-B4) integrity & contract fixes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.adapters.features import FeaturesAdapter
from ign_cli.adapters.maps import MapsAdapter
from ign_cli.adapters.processes import ProcessesAdapter
from ign_cli.adapters.sismologia import SismologiaAdapter
from ign_cli.cache import DiskCache
from ign_cli.cli import main
from ign_cli.config import Config
from ign_cli.errors import SchemaChangedError, UpstreamError
from ign_cli.geo import parse_bbox
from ign_cli.http import HttpClient
from tests.image_helpers import make_png

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _make_client(
    handler: Any,
    tmp_path: Path,
    *,
    use_cache: bool = False,
    verbose: bool = False,
    clock: Any = None,
) -> HttpClient:
    cfg = Config(
        no_cache=not use_cache,
        cache_dir=tmp_path,
        retries=0,
        verbose=verbose,
    )
    cache = DiskCache(tmp_path, enabled=use_cache, clock=clock)
    transport = httpx.MockTransport(handler)
    return HttpClient(cfg, cache=cache, transport=transport, sleep_fn=lambda _: None, clock=clock)


# --- A1: profile distances & elevation gain/loss across gaps ---


@pytest.mark.parametrize(
    "payload",
    [
        {"id": "ElevationProfile", "values": [[-3.39, 37.09, 2200.0], [-3.38, 37.08, 2300.0]]},
        {
            "id": "ElevationProfile",
            "values": [[-3.39, 37.09, 2200.0], [-3.38, 37.08, 2300.0]],
            "distancias_sub": [],
        },
        {
            "id": "ElevationProfile",
            "values": [[-3.39, 37.09, 2200.0], [-3.38, 37.08, 2300.0], [-3.37, 37.07, 2400.0]],
            "distancias_sub": [100.0],
        },
        {
            "id": "ElevationProfile",
            "values": [[-3.39, 37.09, 2200.0], [-3.38, 37.08, 2300.0]],
            "distancias_sub": [100.0, 100.0],
        },
        {
            "id": "ElevationProfile",
            "values": [[-3.39, 37.09, 2200.0], [-3.38, 37.08, 2300.0]],
            "distancias_sub": [-5.0],
        },
        {
            "id": "ElevationProfile",
            "values": [[-3.39, 37.09, 2200.0], [-3.38, 37.08, 2300.0]],
            "distancias_sub": [True],
        },
        {
            "id": "ElevationProfile",
            "values": [[-3.39, 37.09, 2200.0]],
            "distancias_sub": [],
        },
    ],
)
def test_a1_profile_rejects_invalid_distancias_sub(
    tmp_path: Path, payload: dict[str, Any]
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with _make_client(handler, tmp_path) as client, pytest.raises(SchemaChangedError):
        ProcessesAdapter(client).get_elevation_profile((37.09, -3.39), (37.08, -3.38))


def test_a1_profile_ooc_gap_does_not_bridge_gain_and_real_sample(tmp_path: Path) -> None:
    gap_payload = {
        "id": "ElevationProfile",
        "values": [
            [-3.39, 37.09, 100.0],
            [-3.38, 37.08, -9999.0],
            [-3.37, 37.07, 500.0],
            [-3.36, 37.06, 550.0],
        ],
        "distancias_sub": [100.0, 100.0, 100.0],
    }

    def handler_gap(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=gap_payload)

    with _make_client(handler_gap, tmp_path) as client:
        pts, stats, _ = ProcessesAdapter(client).get_elevation_profile(
            (37.09, -3.39), (37.06, -3.36)
        )
    assert len(pts) == 4
    assert stats["total_distance_m"] == 300.0
    # Only 500 -> 550 is contiguous valid; 100 -> -9999 -> 500 is NOT bridged!
    assert stats["elevation_gain_m"] == 50.0
    assert stats["elevation_loss_m"] == 0.0

    # Real 52-point sample from Sierra Nevada
    sample_data = json.loads(
        (FIXTURES / "2026-12-17_profile_sierra_nevada_100m.json").read_text(encoding="utf-8")
    )

    def handler_real(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=sample_data)

    with _make_client(handler_real, tmp_path) as client:
        real_pts, real_stats, _ = ProcessesAdapter(client).get_elevation_profile(
            (37.0945, -3.3960), (37.0558, -3.3661)
        )
    assert len(real_pts) == 52
    assert real_stats["total_distance_m"] == 5049.0


# --- A2: structural image validation & --force preservation ---


def test_a2_corrupt_download_preserves_existing_out_even_with_force(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def _factory(config: Config) -> HttpClient:
        transport = httpx.MockTransport(
            lambda req: httpx.Response(
                200, headers={"Content-Type": "image/tiff"}, content=b"II*\x00"
            )
        )
        return HttpClient(
            config,
            cache=DiskCache(config.cache_dir, enabled=False),
            transport=transport,
        )

    monkeypatch.setattr("ign_cli.commands.dem.make_http_client", _factory)
    existing = tmp_path / "existing.tif"
    existing.write_bytes(b"ORIGINAL_DATA")

    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "dem",
            "--bbox",
            "439800,4474600,440000,4474800",
            "--crs",
            "EPSG:25830",
            "--out",
            str(existing),
            "--force",
        ],
    )
    assert res.exit_code == 7
    assert json.loads(res.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert existing.read_bytes() == b"ORIGINAL_DATA"


def test_a2_wms_dimension_mismatch_raises_schema_changed(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, headers={"Content-Type": "image/png"}, content=make_png(512, 512)
        )

    bbox = parse_bbox("-2.50,36.80,-2.42,36.88")
    with _make_client(handler, tmp_path) as client, pytest.raises(SchemaChangedError):
        MapsAdapter(client).get_map(bbox, width=64, height=64)


# --- A3: sismologia strict item parsing, negative mag, --last > 10d ---


def test_a3_sismologia_distinguishes_empty_unparseable_and_negative_mag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_rss = b"<?xml version='1.0'?><rss><channel><title>IGN</title></channel></rss>"
    with _make_client(
        lambda req: httpx.Response(
            200, headers={"Content-Type": "application/xml"}, content=empty_rss
        ),
        tmp_path,
    ) as client:
        events, _ = SismologiaAdapter(client).get_recent_quakes()
    assert events == []

    # Second item is unparseable; --limit 1 must still catch it!
    mixed_rss = (
        b"<?xml version='1.0' encoding='UTF-8'?>"
        b"<rss xmlns:geo='http://www.w3.org/2003/01/geo/wgs84_pos#'><channel>"
        b"<item>"
        b"<description>Se ha producido un terremoto de magnitud -0.5 en TEST "
        b"en la fecha 17/12/2026 5:45:36</description>"
        b"<geo:lat>36.6</geo:lat><geo:long>-7.3</geo:long>"
        b"</item>"
        b"<item><description>Formato cambiado</description></item>"
        b"</channel></rss>"
    )
    with _make_client(
        lambda req: httpx.Response(
            200, headers={"Content-Type": "application/xml"}, content=mixed_rss
        ),
        tmp_path,
    ) as client, pytest.raises(SchemaChangedError):
        SismologiaAdapter(client).get_recent_quakes(limit=1)

    # Negative magnitude alone parses cleanly
    neg_rss = (
        b"<?xml version='1.0' encoding='UTF-8'?>"
        b"<rss xmlns:geo='http://www.w3.org/2003/01/geo/wgs84_pos#'><channel>"
        b"<item>"
        b"<description>Se ha producido un terremoto de magnitud -0.5 en TEST "
        b"en la fecha 17/12/2026 5:45:36</description>"
        b"<geo:lat>36.6</geo:lat><geo:long>-7.3</geo:long>"
        b"</item>"
        b"</channel></rss>"
    )
    with _make_client(
        lambda req: httpx.Response(
            200, headers={"Content-Type": "application/xml"}, content=neg_rss
        ),
        tmp_path,
    ) as client:
        neg_events, _ = SismologiaAdapter(client).get_recent_quakes()
    assert len(neg_events) == 1
    assert neg_events[0].magnitude == -0.5

    # --last 30d rejected with USAGE exit 2
    runner = CliRunner()
    res_30d = runner.invoke(main, ["quakes", "--last", "30d"])
    assert res_30d.exit_code == 2
    assert json.loads(res_30d.stderr)["error"]["code"] == "USAGE"


# --- A4: entity validation in search & bounds ---


def test_a4_search_and_bounds_reject_incomplete_or_null_geometry(tmp_path: Path) -> None:
    bad_search = {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "id": "1", "properties": {}, "geometry": None}],
    }
    with (
        _make_client(lambda req: httpx.Response(200, json=bad_search), tmp_path) as client,
        pytest.raises(SchemaChangedError),
    ):
        FeaturesAdapter(client).search_toponyms(query="Madrid")

    bad_bounds_null_geom = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "1",
                "geometry": None,
                "properties": {"nameunit": "Madrid", "nationallevelname": "Municipio"},
            }
        ],
    }
    with _make_client(
        lambda req: httpx.Response(200, json=bad_bounds_null_geom), tmp_path
    ) as client:
        # skipGeometry=true allows null geometry
        units, _ = FeaturesAdapter(client).get_admin_units(name="Madrid", include_geometry=False)
        assert len(units) == 1
        # include_geometry=True rejects null geometry
        with pytest.raises(SchemaChangedError):
            FeaturesAdapter(client).get_admin_units(name="Madrid", include_geometry=True)


# --- B1, B2, B3, B4: verbose stderr, cache retrieved_at, schema eviction, redirects ---


def test_b1_verbose_error_keeps_stderr_valid_single_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def _factory(config: Config) -> HttpClient:
        transport = httpx.MockTransport(
            lambda req: httpx.Response(
                500, text="boom"
            )
        )
        return HttpClient(
            config,
            cache=DiskCache(config.cache_dir, enabled=False),
            transport=transport,
        )

    monkeypatch.setattr("ign_cli.commands.elevation.make_http_client", _factory)
    runner = CliRunner()
    res = runner.invoke(main, ["--verbose", "elevation", "--lat", "36.84", "--lon", "-2.46"])
    assert res.exit_code == 5
    parsed = json.loads(res.stderr)
    assert parsed["error"]["code"] == "UPSTREAM_ERROR"


def test_b2_and_b3_cache_preserves_retrieved_at_and_evicts_bad_schema(tmp_path: Path) -> None:
    now = [1_700_000_000.0]  # 2023-11-14T22:13:20Z
    calls = [0]

    def handler_elev(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            # First call returns bad schema (missing 'values') -> must NOT stay cached!
            return httpx.Response(200, json={"unexpected": True})
        return httpx.Response(200, json={"id": "GetElevacion", "values": [17.26]})

    with _make_client(handler_elev, tmp_path, use_cache=True, clock=lambda: now[0]) as client:
        with pytest.raises(SchemaChangedError):
            ProcessesAdapter(client).get_elevation([(36.84, -2.46)])
        # Second call recovers automatically and caches at T1
        pts, resp1 = ProcessesAdapter(client).get_elevation([(36.84, -2.46)])
        assert pts[0].elevation_m == 17.26
        assert resp1.cached is False
        t1_str = resp1.retrieved_at

        # Advance clock by 1 hour -> cache hit must keep original T1 retrieved_at!
        now[0] += 3600.0
        pts2, resp2 = ProcessesAdapter(client).get_elevation([(36.84, -2.46)])
        assert resp2.cached is True
        assert resp2.retrieved_at == t1_str


def test_b4_blocks_downgrade_or_external_redirects_and_cross_origin_pagination(
    tmp_path: Path,
) -> None:
    def handler_http_downgrade(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://www.ign.es/other"})

    with _make_client(handler_http_downgrade, tmp_path) as client, pytest.raises(UpstreamError):
        client.get_json("https://www.ign.es/start")

    def handler_external_host(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://evil.example/steal"})

    with _make_client(handler_external_host, tmp_path) as client, pytest.raises(UpstreamError):
        client.get_json("https://www.ign.es/start")

    def handler_bad_next(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "id": "1",
                        "geometry": None,
                        "properties": {"nameunit": "Almería", "nationallevelname": "Municipio"},
                    }
                ],
                "links": [{"rel": "next", "href": "https://evil.example/page2"}],
            },
        )

    with _make_client(handler_bad_next, tmp_path) as client, pytest.raises(SchemaChangedError):
        FeaturesAdapter(client).get_admin_units(name="Almería", max_features=10)
