# SPDX-License-Identifier: MIT
"""Offline CliRunner tests for elevation, profile, and bounds commands."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.cache import DiskCache
from ign_cli.cli import main
from ign_cli.config import Config
from ign_cli.http import HttpClient

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _patch_http(monkeypatch: pytest.MonkeyPatch, module_path: str, handler: Any) -> None:
    def _factory(config: Config) -> HttpClient:
        cache = DiskCache(config.cache_dir, enabled=False)
        transport = httpx.MockTransport(handler)
        return HttpClient(config, cache=cache, transport=transport, sleep_fn=lambda _: None)

    monkeypatch.setattr(f"{module_path}.make_http_client", _factory)


def test_cli_elevation_point_points_stats_and_ooc(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    almeria = _load_fixture("2026-12-17_get_elevation_almeria.json")
    ooc = _load_fixture("2026-12-17_get_elevation_ooc.json")
    stats = _load_fixture("2026-12-17_simplified_statistics_almeria.json")

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "bbox" in body["inputs"]:
            return httpx.Response(200, json=stats)
        if body["inputs"]["geom"] in ("POINT(0 0)", "POINT(0.0 0.0)"):
            return httpx.Response(200, json=ooc)
        if body["inputs"]["geom"].startswith("MULTIPOINT"):
            return httpx.Response(
                200,
                json={
                    "id": "GetElevacion",
                    "values": [[-2.46, 36.84, 17.26], [-2.45, 36.85, 22.5]],
                },
            )
        return httpx.Response(200, json=almeria)

    _patch_http(monkeypatch, "ign_cli.commands.elevation", handler)
    runner = CliRunner()

    # 1. Single point + --provenance
    res = runner.invoke(main, ["--provenance", "elevation", "--lat", "36.84", "--lon", "-2.46"])
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["command"] == "elevation"
    assert data["ok"] is True
    assert data["results"][0]["elevation_m"] == 17.26
    assert data["meta"]["attribution"] == "CC-BY 4.0 scne.es"
    assert data["meta"]["request"]["http_status"] == 200

    # 2. GeoJSON --points file
    pts_file = tmp_path / "pts.geojson"
    pts_file.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-2.46, 36.84]},
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-2.45, 36.85]},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    res_pts = runner.invoke(main, ["elevation", "--points", str(pts_file)])
    assert res_pts.exit_code == 0
    assert len(json.loads(res_pts.stdout)["results"]) == 2

    # 3. --bbox --stats
    res_stats = runner.invoke(main, ["elevation", "--bbox", "-2.47,36.83,-2.45,36.85", "--stats"])
    assert res_stats.exit_code == 0
    assert json.loads(res_stats.stdout)["results"][0]["max_m"] == 95.53

    # 4. Out of coverage -> exit 3
    res_ooc = runner.invoke(main, ["elevation", "--lat", "0", "--lon", "0"])
    assert res_ooc.exit_code == 3
    assert json.loads(res_ooc.stderr)["error"]["code"] == "NO_DATA"

    # 5. Invalid usage -> exit 2
    res_bad = runner.invoke(main, ["elevation", "--bbox", "-2.47,36.83,-2.45,36.85"])
    assert res_bad.exit_code == 2
    assert json.loads(res_bad.stderr)["error"]["code"] == "USAGE"

    # 6. --dry-run (both before and after subcommand!)
    res_dry = runner.invoke(main, ["--dry-run", "elevation", "--lat", "36.84", "--lon", "-2.46"])
    assert res_dry.exit_code == 0
    assert json.loads(res_dry.stdout)["results"][0]["dry_run"] is True

    res_dry_after = runner.invoke(
        main, ["elevation", "--lat", "36.84", "--lon", "-2.46", "--dry-run"]
    )
    assert res_dry_after.exit_code == 0
    assert json.loads(res_dry_after.stdout)["results"][0]["dry_run"] is True

    # 7. Non-geographic CRS rejected on --lat/--lon -> exit 2
    res_crs = runner.invoke(
        main, ["elevation", "--lat", "36.84", "--lon", "-2.46", "--crs", "EPSG:25830"]
    )
    assert res_crs.exit_code == 2
    assert json.loads(res_crs.stderr)["error"]["code"] == "USAGE"

    # 8. Non-numeric GeoJSON coordinates -> exit 2 (no traceback)
    bad_pts = tmp_path / "bad_pts.geojson"
    bad_pts.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "geometry": {"type": "Point", "coordinates": ["x", 2]}}
                ],
            }
        ),
        encoding="utf-8",
    )
    res_bad_pts = runner.invoke(main, ["elevation", "--points", str(bad_pts), "--dry-run"])
    assert res_bad_pts.exit_code == 2
    assert json.loads(res_bad_pts.stderr)["error"]["code"] == "USAGE"

    # 9. --timeout nan/inf -> exit 2
    for bad_t in ("nan", "inf"):
        res_t = runner.invoke(
            main, ["--timeout", bad_t, "elevation", "--lat", "36.84", "--lon", "-2.46", "--dry-run"]
        )
        assert res_t.exit_code == 2
        assert json.loads(res_t.stderr)["error"]["code"] == "USAGE"


def test_cli_profile_ndjson_dry_run_and_short_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    profile_json = _load_fixture("2026-12-17_elevation_profile_sierra_nevada.json")

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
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

    _patch_http(monkeypatch, "ign_cli.commands.profile", handler)
    runner = CliRunner()

    res = runner.invoke(
        main,
        ["--format", "ndjson", "profile", "--from", "37.0945,-3.3960", "--to", "37.0558,-3.3661"],
    )
    assert res.exit_code == 0
    lines = [json.loads(line) for line in res.stdout.strip().splitlines()]
    assert len(lines) == 5
    assert lines[0]["dist_m"] == 0.0

    res_short = runner.invoke(
        main,
        ["profile", "--from", "37.0945,-3.3960", "--to", "37.0945,-3.3920", "--distance", "5"],
    )
    assert res_short.exit_code == 0
    assert "warnings" in json.loads(res_short.stdout)["meta"]

    res_dry = runner.invoke(
        main,
        ["profile", "--from", "37.0945,-3.3960", "--to", "37.0558,-3.3661", "--dry-run"],
    )
    assert res_dry.exit_code == 0
    assert json.loads(res_dry.stdout)["results"][0]["dry_run"] is True

    res_ndjson_after = runner.invoke(
        main,
        ["profile", "--from", "37.0945,-3.3960", "--to", "37.0558,-3.3661", "--format", "ndjson"],
    )
    assert res_ndjson_after.exit_code == 0
    assert len(res_ndjson_after.stdout.strip().splitlines()) == 5


def test_cli_bounds_out_force_and_empty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    skipgeom = _load_fixture("2026-12-17_adminunit_almeria_skipgeom.json")
    with_geom = _load_fixture("2026-12-17_adminunit_almeria_geom.json")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("nameunit") == "Inexistente":
            return httpx.Response(200, json={"type": "FeatureCollection", "features": []})
        if request.url.params.get("skipGeometry") == "true":
            return httpx.Response(200, json=skipgeom)
        return httpx.Response(200, json=with_geom)

    _patch_http(monkeypatch, "ign_cli.commands.bounds", handler)
    runner = CliRunner()

    res = runner.invoke(main, ["bounds", "--name", "Almería", "--level", "municipio"])
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert len(payload["results"]) == 1
    assert payload["results"][0]["national_code"] == "34010404013"
    assert payload["meta"]["attribution"] == "CC-BY 4.0 scne.es"

    out_file = tmp_path / "almeria.geojson"
    # --out implies --geometry even without explicit --geometry flag
    res_out = runner.invoke(main, ["bounds", "--name", "Almería", "--out", str(out_file)])
    assert res_out.exit_code == 0
    assert out_file.exists()
    written_fc = json.loads(out_file.read_text(encoding="utf-8"))
    assert written_fc["type"] == "FeatureCollection"
    assert written_fc["features"][0]["geometry"]["type"] == "MultiPolygon"

    # Existing --out without --force -> exit 2 before HTTP call
    calls_before_exists = [0]

    def counting_handler(request: httpx.Request) -> httpx.Response:
        calls_before_exists[0] += 1
        return handler(request)

    _patch_http(monkeypatch, "ign_cli.commands.bounds", counting_handler)
    res_exists = runner.invoke(
        main, ["bounds", "--name", "Almería", "--geometry", "--out", str(out_file)]
    )
    assert res_exists.exit_code == 2
    assert calls_before_exists[0] == 0

    # Projected CRS rejected on bounds (both --bbox and --name) -> exit 2
    res_crs = runner.invoke(
        main,
        ["bounds", "--crs", "EPSG:25830", "--bbox", "440000,4474600,441000,4475000", "--dry-run"],
    )
    assert res_crs.exit_code == 2

    res_crs_name = runner.invoke(
        main,
        ["bounds", "--name", "Madrid", "--crs", "EPSG:25830", "--dry-run"],
    )
    assert res_crs_name.exit_code == 2

    # Empty --name -> exit 2
    res_blank = runner.invoke(main, ["bounds", "--name", "   "])
    assert res_blank.exit_code == 2

    # Empty result -> exit 3
    res_empty = runner.invoke(main, ["bounds", "--name", "Inexistente"])
    assert res_empty.exit_code == 3
