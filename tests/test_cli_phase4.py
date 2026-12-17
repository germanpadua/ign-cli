# SPDX-License-Identifier: MIT
"""Offline CliRunner tests for transform, search, dem, and quakes commands."""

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
from tests.image_helpers import make_tiff

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _patch_http(monkeypatch: pytest.MonkeyPatch, module_path: str, handler: Any) -> None:
    def _factory(config: Config) -> HttpClient:
        cache = DiskCache(config.cache_dir, enabled=False)
        transport = httpx.MockTransport(handler)
        return HttpClient(config, cache=cache, transport=transport, sleep_fn=lambda _: None)

    monkeypatch.setattr(f"{module_path}.make_http_client", _factory)


def test_cli_transform_and_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    tx_json = json.loads((FIXTURES / "2026-12-17_transform_4326_25830.json").read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=tx_json)

    _patch_http(monkeypatch, "ign_cli.commands.transform", handler)
    runner = CliRunner()

    res = runner.invoke(
        main, ["transform", "--from", "4326", "--to", "25830", "--", "-2.46", "36.84"]
    )
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["command"] == "transform"
    assert data["results"][0]["x"] == 548147.764
    assert data["meta"]["attribution"] == "CC-BY 4.0 scne.es"

    res_dry = runner.invoke(
        main,
        ["transform", "--from", "4326", "--to", "25830", "--dry-run", "--", "-2.46", "36.84"],
    )
    assert res_dry.exit_code == 0
    assert json.loads(res_dry.stdout)["results"][0]["dry_run"] is True

    # Negative coordinate without '--' -> exit 2 USAGE
    res_no_sep = runner.invoke(
        main, ["transform", "--from", "4326", "--to", "25830", "-2.46", "36.84"]
    )
    assert res_no_sep.exit_code == 2
    assert json.loads(res_no_sep.stderr)["error"]["code"] == "USAGE"


def test_cli_search_toponyms(monkeypatch: pytest.MonkeyPatch) -> None:
    ngbe_json = json.loads((FIXTURES / "2026-12-17_namedplace_sierra_nevada.json").read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("etiqueta") == "NoExiste":
            return httpx.Response(200, json={"type": "FeatureCollection", "features": []})
        return httpx.Response(200, json=ngbe_json)

    _patch_http(monkeypatch, "ign_cli.commands.search", handler)
    runner = CliRunner()

    res = runner.invoke(main, ["search", "Sierra Nevada", "--limit", "5"])
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert len(data["results"]) == 2
    assert data["results"][0]["label"] == "Sierra Nevada"
    assert data["meta"]["attribution"] == "CC-BY 4.0 scne.es"

    res_empty = runner.invoke(main, ["search", "NoExiste"])
    assert res_empty.exit_code == 3
    assert json.loads(res_empty.stderr)["error"]["code"] == "NO_DATA"

    res_dry = runner.invoke(main, ["search", "--bbox", "-3.45,37.00,-3.30,37.15", "--dry-run"])
    assert res_dry.exit_code == 0
    assert json.loads(res_dry.stdout)["results"][0]["dry_run"] is True


def test_cli_dem_direct_25830_auto_4326_and_guards(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    tiff_bytes = make_tiff(8, 8)

    tx_calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api-processes.idee.es":
            tx_calls[0] += 1
            body = json.loads(request.content)
            x, y = body["inputs"]["points"]
            return httpx.Response(
                200,
                json={
                    "x": 439800.0 if x < -3.715 else 440000.0,
                    "y": 4474600.0 if y < 40.405 else 4474800.0,
                },
            )
        return httpx.Response(200, headers={"Content-Type": "image/tiff"}, content=tiff_bytes)

    _patch_http(monkeypatch, "ign_cli.commands.dem", handler)
    runner = CliRunner()

    # 1. Direct EPSG:25830
    out_tif = tmp_path / "mdt25.tif"
    res = runner.invoke(
        main,
        [
            "dem",
            "--bbox",
            "439800,4474600,440000,4474800",
            "--crs",
            "EPSG:25830",
            "--res",
            "25",
            "--out",
            str(out_tif),
        ],
    )
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["results"][0]["coverage"] == "Elevacion25830_25"
    assert data["meta"]["attribution"] == "MDT25-cob2 2015-2021 CC-BY 4.0 scne.es"
    assert out_tif.read_bytes() == tiff_bytes

    # 2. Existing --out without --force -> exit 2
    res_exists = runner.invoke(
        main,
        [
            "dem",
            "--bbox",
            "439800,4474600,440000,4474800",
            "--crs",
            "EPSG:25830",
            "--out",
            str(out_tif),
        ],
    )
    assert res_exists.exit_code == 2

    # 3. Auto-transform EPSG:4326 bbox -> EPSG:25830 (4 corners)
    out_geo = tmp_path / "mdt_geo.tif"
    res_geo = runner.invoke(
        main,
        ["dem", "--bbox", "-3.72,40.40,-3.71,40.41", "--res", "25", "--out", str(out_geo)],
    )
    assert res_geo.exit_code == 0
    assert tx_calls[0] == 4
    assert out_geo.read_bytes() == tiff_bytes

    # 3b. --dry-run with geographic bbox shows placeholder subsets, not degrees
    res_dry_geo = runner.invoke(
        main,
        ["dem", "--bbox", "-3.72,40.40,-3.71,40.41", "--dry-run"],
    )
    assert res_dry_geo.exit_code == 0
    dry_geo = json.loads(res_dry_geo.stdout)["results"][0]
    assert dry_geo["params"]["subset"] == [
        "x(<min_x_25830>,<max_x_25830>)",
        "y(<min_y_25830>,<max_y_25830>)",
    ]
    assert dry_geo["input_crs"] == "EPSG:4326"

    # 4. >4096 px -> exit 2
    res_huge = runner.invoke(
        main,
        [
            "dem",
            "--bbox",
            "430000,4400000,480000,4500000",
            "--crs",
            "EPSG:25830",
            "--res",
            "5",
            "--out",
            str(tmp_path / "huge.tif"),
        ],
    )
    assert res_huge.exit_code == 2

    # 5. --dry-run
    res_dry = runner.invoke(
        main,
        [
            "dem",
            "--bbox",
            "439800,4474600,440000,4474800",
            "--crs",
            "EPSG:25830",
            "--dry-run",
        ],
    )
    assert res_dry.exit_code == 0
    assert json.loads(res_dry.stdout)["results"][0]["dry_run"] is True


def test_cli_quakes(monkeypatch: pytest.MonkeyPatch) -> None:
    rss_xml = (FIXTURES / "2026-12-17_sismologia_georss.xml").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "application/xml"}, content=rss_xml)

    _patch_http(monkeypatch, "ign_cli.commands.quakes", handler)
    runner = CliRunner()

    res = runner.invoke(main, ["quakes", "--min-mag", "3.0", "--limit", "5"])
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert len(data["results"]) == 1
    assert data["results"][0]["magnitude"] == 3.6
    assert data["meta"]["attribution"] == "CC-BY 4.0 scne.es"

    res_none = runner.invoke(main, ["quakes", "--min-mag", "9.0"])
    assert res_none.exit_code == 3
    assert json.loads(res_none.stderr)["error"]["code"] == "NO_DATA"

    res_dry = runner.invoke(main, ["quakes", "--dry-run"])
    assert res_dry.exit_code == 0
    assert json.loads(res_dry.stdout)["results"][0]["dry_run"] is True
