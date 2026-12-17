# SPDX-License-Identifier: MIT
"""Offline CliRunner tests for map and ortho commands."""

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
from tests.image_helpers import make_jpeg, make_png

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _patch_http(monkeypatch: pytest.MonkeyPatch, module_path: str, handler: Any) -> None:
    def _factory(config: Config) -> HttpClient:
        cache = DiskCache(config.cache_dir, enabled=False)
        transport = httpx.MockTransport(handler)
        return HttpClient(config, cache=cache, transport=transport, sleep_fn=lambda _: None)

    monkeypatch.setattr(f"{module_path}.make_http_client", _factory)


def test_cli_map_download_dry_run_and_guards(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    png_bytes = make_png(512, 512)
    xml_err = (FIXTURES / "2026-12-17_wms_service_exception_5000.xml").read_bytes()
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if request.url.params.get("LAYERS") == "OI.OrthoimageCoverage":
            return httpx.Response(200, headers={"Content-Type": "text/xml"}, content=xml_err)
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=png_bytes)

    _patch_http(monkeypatch, "ign_cli.commands.map", handler)
    runner = CliRunner()
    out_file = tmp_path / "almeria.png"

    # 1. Valid download
    res = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.50,36.80,-2.42,36.88",
            "--layer",
            "ign-base",
            "--size",
            "512x512",
            "--out",
            str(out_file),
        ],
    )
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["command"] == "map"
    assert payload["results"][0]["bytes"] == len(png_bytes)
    assert payload["meta"]["attribution"] == "CC-BY 4.0 scne.es"
    assert out_file.read_bytes() == png_bytes

    # 2. Existing --out without --force fails fast with 0 HTTP calls
    calls_before = calls[0]
    res_exists = runner.invoke(
        main,
        ["map", "--bbox", "-2.50,36.80,-2.42,36.88", "--out", str(out_file)],
    )
    assert res_exists.exit_code == 2
    assert calls[0] == calls_before

    # 3. Size > 4096 -> exit 2
    res_size = runner.invoke(
        main,
        ["map", "--bbox", "-2.50,36.80,-2.42,36.88", "--size", "5000x5000", "--out", str(out_file)],
    )
    assert res_size.exit_code == 2

    # 4. HTTP 200 XML exception -> exit 5
    res_xml = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.50,36.80,-2.42,36.88",
            "--layer",
            "pnoa",
            "--out",
            str(tmp_path / "pnoa.png"),
        ],
    )
    assert res_xml.exit_code == 5
    assert json.loads(res_xml.stderr)["error"]["code"] == "UPSTREAM_ERROR"

    # 5. --dry-run after subcommand
    res_dry = runner.invoke(
        main,
        ["map", "--bbox", "-2.50,36.80,-2.42,36.88", "--layer", "pnoa", "--dry-run"],
    )
    assert res_dry.exit_code == 0
    dry_data = json.loads(res_dry.stdout)
    assert dry_data["results"][0]["dry_run"] is True
    assert dry_data["meta"]["attribution"] == "PNOA CC-BY 4.0 scne.es"

    # 6. Unwritable --out path returns JSON USAGE error (exit 2), not traceback
    not_a_dir = tmp_path / "notdir"
    not_a_dir.write_text("x", encoding="utf-8")
    res_unwritable = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.50,36.80,-2.42,36.88",
            "--size",
            "512x512",
            "--out",
            str(not_a_dir / "x.png"),
        ],
    )
    assert res_unwritable.exit_code == 2
    assert res_unwritable.stdout == ""
    assert json.loads(res_unwritable.stderr)["error"]["code"] == "USAGE"


def test_cli_ortho_historic_empty_tile_and_list_years(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    valid_jpeg = make_jpeg(1024, 768, pad_to=12000)
    empty_jpeg = make_jpeg(1024, 768, blank=True)
    caps_xml = (FIXTURES / "2026-12-17_pnoa_historico_caps_trimmed.xml").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("REQUEST") == "GetCapabilities":
            return httpx.Response(200, headers={"Content-Type": "text/xml"}, content=caps_xml)
        if request.url.params.get("LAYERS") == "PNOA2022":
            return httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=empty_jpeg)
        return httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=valid_jpeg)

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    runner = CliRunner()

    # 1. Historic year " 2020 " (normalized) -> literal PNOA 2020 attribution
    out_2020 = tmp_path / "madrid-2020.jpg"
    res_2020 = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-3.72,40.40,-3.68,40.43",
            "--year",
            " 2020 ",
            "--out",
            str(out_2020),
        ],
    )
    assert res_2020.exit_code == 0
    data_2020 = json.loads(res_2020.stdout)
    assert data_2020["results"][0]["layer"] == "PNOA2020"
    assert data_2020["results"][0]["year"] == "2020"
    assert data_2020["meta"]["attribution"] == "PNOA 2020 CC-BY 4.0 scne.es"
    assert out_2020.read_bytes() == valid_jpeg

    # 2. Empty 379 B tile for 2022 -> exit 3 and file NOT created
    out_2022 = tmp_path / "madrid-2022.jpg"
    res_2022 = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-3.72,40.40,-3.68,40.43",
            "--year",
            "2022",
            "--out",
            str(out_2022),
        ],
    )
    assert res_2022.exit_code == 3
    assert json.loads(res_2022.stderr)["error"]["code"] == "NO_DATA"
    assert not out_2022.exists()

    # 3. --list-years
    res_list = runner.invoke(main, ["ortho", "--list-years", "--format", "json"])
    assert res_list.exit_code == 0
    list_data = json.loads(res_list.stdout)
    assert [x["layer"] for x in list_data["results"]] == [
        "PNOA2024",
        "PNOA2020",
        "AMS_1956-1957",
        "Nacional_1981-1986",
    ]

    # 4. --dry-run
    res_dry = runner.invoke(
        main,
        ["ortho", "--bbox", "-3.72,40.40,-3.68,40.43", "--year", "2020", "--dry-run"],
    )
    assert res_dry.exit_code == 0
    assert json.loads(res_dry.stdout)["results"][0]["dry_run"] is True
