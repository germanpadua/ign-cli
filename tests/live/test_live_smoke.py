# SPDX-License-Identifier: MIT
"""Opt-in live integration tests against official IGN/CNIG/IDEE services.

Run only when explicitly enabled:
    IGN_CLI_LIVE=1 .venv/bin/pytest -m live -q
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from ign_cli.cli import main

_LIVE_BUDGET = int(os.environ.get("IGN_CLI_LIVE_LIMIT", "15"))
_LIVE_CALLS = 0


def _invoke_live(args: list[str]) -> dict[str, Any]:
    global _LIVE_CALLS
    _LIVE_CALLS += 1
    if _LIVE_CALLS > _LIVE_BUDGET:
        pytest.fail(f"IGN_CLI_LIVE_LIMIT ({_LIVE_BUDGET}) exceeded")
    runner = CliRunner()
    res = runner.invoke(main, args)
    assert res.exit_code == 0, f"stderr={res.stderr} stdout={res.stdout}"
    data: dict[str, Any] = json.loads(res.stdout)
    assert data["ok"] is True
    assert data["meta"]["attribution"]
    return data


@pytest.mark.live
def test_live_elevation() -> None:
    data = _invoke_live(["elevation", "--lat", "36.84", "--lon", "-2.46", "--no-cache"])
    assert data["command"] == "elevation"
    assert 10.0 <= data["results"][0]["elevation_m"] <= 30.0


@pytest.mark.live
def test_live_profile() -> None:
    data = _invoke_live(
        [
            "profile",
            "--from",
            "37.0945,-3.3960",
            "--to",
            "37.0558,-3.3661",
            "--distance",
            "500",
            "--no-cache",
        ]
    )
    assert data["command"] == "profile"
    assert len(data["results"]) >= 2


@pytest.mark.live
def test_live_bounds() -> None:
    data = _invoke_live(["bounds", "--name", "Almería", "--level", "municipio", "--no-cache"])
    assert data["command"] == "bounds"
    assert data["results"][0]["national_code"] == "34010404013"


@pytest.mark.live
def test_live_map(tmp_path: Path) -> None:
    out_file = tmp_path / "map.png"
    data = _invoke_live(
        [
            "map",
            "--bbox",
            "-2.50,36.80,-2.42,36.88",
            "--size",
            "64x64",
            "--out",
            str(out_file),
            "--no-cache",
        ]
    )
    assert data["command"] == "map"
    assert out_file.exists()
    assert out_file.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.live
def test_live_ortho(tmp_path: Path) -> None:
    out_file = tmp_path / "ortho.jpg"
    data = _invoke_live(
        [
            "ortho",
            "--bbox",
            "-3.72,40.40,-3.68,40.43",
            "--year",
            "2020",
            "--size",
            "64x64",
            "--out",
            str(out_file),
            "--no-cache",
        ]
    )
    assert data["command"] == "ortho"
    assert data["meta"]["attribution"] == "PNOA 2020 CC-BY 4.0 scne.es"
    assert out_file.exists()
    assert out_file.read_bytes().startswith(b"\xff\xd8\xff")


@pytest.mark.live
def test_live_transform() -> None:
    data = _invoke_live(
        ["transform", "--from", "4326", "--to", "25830", "--no-cache", "--", "-2.46", "36.84"]
    )
    assert data["command"] == "transform"
    assert abs(data["results"][0]["x"] - 548147.764) < 0.05


@pytest.mark.live
def test_live_search() -> None:
    data = _invoke_live(["search", "Sierra Nevada", "--limit", "3", "--no-cache"])
    assert data["command"] == "search"
    assert len(data["results"]) >= 1


@pytest.mark.live
def test_live_dem(tmp_path: Path) -> None:
    out_file = tmp_path / "mdt.tif"
    data = _invoke_live(
        [
            "dem",
            "--bbox",
            "439800,4474600,440000,4474800",
            "--crs",
            "EPSG:25830",
            "--res",
            "25",
            "--out",
            str(out_file),
            "--no-cache",
        ]
    )
    assert data["command"] == "dem"
    assert data["results"][0]["width"] == 8
    assert data["results"][0]["height"] == 8
    assert data["meta"]["attribution"] == "MDT25-cob2 2015-2021 CC-BY 4.0 scne.es"
    assert out_file.exists()


@pytest.mark.live
def test_live_quakes() -> None:
    data = _invoke_live(["quakes", "--limit", "3", "--no-cache"])
    assert data["command"] == "quakes"
    assert len(data["results"]) >= 1
