# SPDX-License-Identifier: MIT
"""Regression tests for v0.1.1 (closed polygon rings and PNG blank-tile detection)."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path
from typing import Any

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.cli import main
from ign_cli.config import Config
from ign_cli.http import HttpClient, is_blank_image
from ign_cli.images import _is_blank_png
from tests.image_helpers import make_jpeg

_ORIG_HTTP_INIT = HttpClient.__init__


def _patch_http(monkeypatch: pytest.MonkeyPatch, _module: str, handler: Any) -> None:
    transport = httpx.MockTransport(handler)

    def _patched_init(self: HttpClient, config: Config, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        kwargs["sleep_fn"] = lambda _: None
        _ORIG_HTTP_INIT(self, config, **kwargs)

    monkeypatch.setattr(HttpClient, "__init__", _patched_init)


def _png_chunk(ctype: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + ctype
        + payload
        + struct.pack(">I", zlib.crc32(ctype + payload) & 0xFFFFFFFF)
    )


def _build_raw_png(width: int, height: int, color_type: int, raw_scanlines: bytes) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw_scanlines))
        + _png_chunk(b"IEND", b"")
    )


def _admin_feature(geometry: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "1174544",
                "properties": {
                    "nameunit": "Almería",
                    "nationallevelname": "Municipio",
                    "natcode": "34010404013",
                    "country": "ES",
                },
                "geometry": geometry,
            }
        ],
    }


@pytest.mark.parametrize(
    "bad_geometry",
    [
        # 1. Open exterior Polygon ring (exact reproduced case)
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]]},
        # 2. Closed exterior ring with an open interior hole ring
        {
            "type": "Polygon",
            "coordinates": [
                [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
                [[1, 1], [2, 1], [2, 2], [1, 2]],
            ],
        },
        # 3. MultiPolygon whose second polygon has an open ring
        {
            "type": "MultiPolygon",
            "coordinates": [
                [[[0, 0], [1, 0], [1, 1], [0, 0]]],
                [[[2, 2], [3, 2], [3, 3], [2, 3]]],
            ],
        },
    ],
)
def test_v011_bounds_rejects_open_rings_and_preserves_existing_out(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    bad_geometry: dict[str, Any],
) -> None:
    payload = _admin_feature(bad_geometry)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    _patch_http(monkeypatch, "ign_cli.commands.bounds", handler)
    runner = CliRunner()

    # --geometry rejects open ring with exit 7 SCHEMA_CHANGED
    res_geom = runner.invoke(
        main,
        ["bounds", "--name", "Almería", "--geometry", "--no-cache"],
    )
    assert res_geom.exit_code == 7
    assert res_geom.stdout == ""
    err = json.loads(res_geom.stderr)["error"]
    assert err["code"] == "SCHEMA_CHANGED"

    # --out with --force must NOT overwrite existing file or auto-close ring
    out_file = tmp_path / "existing.geojson"
    sentinel = b'{"sentinel":"keep-me"}'
    out_file.write_bytes(sentinel)

    res_out = runner.invoke(
        main,
        [
            "bounds",
            "--name",
            "Almería",
            "--out",
            str(out_file),
            "--force",
            "--no-cache",
        ],
    )
    assert res_out.exit_code == 7
    assert res_out.stdout == ""
    assert json.loads(res_out.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_file.read_bytes() == sentinel


def test_v011_bounds_accepts_closed_rings_holes_multipolygon_and_skip_geometry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    geometries: list[dict[str, Any] | None] = [
        # Closed Polygon with closed interior hole
        {
            "type": "Polygon",
            "coordinates": [
                [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
                [[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]],
            ],
        },
        # Closed MultiPolygon
        {
            "type": "MultiPolygon",
            "coordinates": [
                [[[0, 0], [1, 0], [1, 1], [0, 0]]],
                [[[2, 2], [3, 2], [3, 3], [2, 2]]],
            ],
        },
    ]

    runner = CliRunner()
    for idx, geom in enumerate(geometries):
        payload = _admin_feature(geom)
        _patch_http(
            monkeypatch,
            "ign_cli.commands.bounds",
            lambda req, p=payload: httpx.Response(200, json=p),
        )
        out_file = tmp_path / f"ok-{idx}.geojson"
        res = runner.invoke(
            main,
            ["bounds", "--name", "Almería", "--out", str(out_file), "--no-cache"],
        )
        assert res.exit_code == 0
        body = json.loads(res.stdout)
        assert body["ok"] is True
        written = json.loads(out_file.read_text(encoding="utf-8"))
        assert written["features"][0]["geometry"] == geom

    # skipGeometry=true default still succeeds when geometry is null
    null_payload = _admin_feature(None)

    def handler_skip(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("skipGeometry") == "true"
        return httpx.Response(200, json=null_payload)

    _patch_http(monkeypatch, "ign_cli.commands.bounds", handler_skip)
    res_skip = runner.invoke(main, ["bounds", "--name", "Almería", "--no-cache"])
    assert res_skip.exit_code == 0
    assert json.loads(res_skip.stdout)["ok"] is True


def test_v011_ortho_mixed_rgba_png_is_not_false_no_data(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Exact reproduced 2x2 8-bit RGBA PNG:
    # Row 0 (filter 0): transparent red + transparent blue (different RGB, alpha=0)
    # Row 1 (filter 0): opaque green + opaque green (uniform within row 1)
    raw = bytes.fromhex("00 ff000000 0000ff00 00 00ff00ff 00ff00ff")
    png_bytes = _build_raw_png(2, 2, 6, raw)

    assert _is_blank_png(png_bytes) is False
    assert is_blank_image(png_bytes, "image/png") is False

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=png_bytes)

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    out_file = tmp_path / "mixed.png"
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-3.72,40.40,-3.68,40.43",
            "--size",
            "2x2",
            "--image-format",
            "png",
            "--out",
            str(out_file),
            "--no-cache",
        ],
    )
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["ok"] is True
    assert payload["results"][0]["width"] == 2
    assert payload["results"][0]["height"] == 2
    assert out_file.read_bytes() == png_bytes


def test_v011_blank_png_filters_transparency_uniform_and_1x1() -> None:
    # 1. All-transparent RGBA with varying RGB across rows -> blank (True)
    trans_varying = _build_raw_png(
        2, 2, 6, bytes.fromhex("00 ff000000 00ff0000 00 0000ff00 12345600")
    )
    assert is_blank_image(trans_varying, "image/png") is True

    # 2. Uniform 2x2 RGB across all PNG filters (0 None, 1 Sub, 2 Up, 3 Avg, 4 Paeth)
    # Pixel = (0x80, 0x80, 0x80)
    row_f0 = b"\x00" + b"\x80\x80\x80" * 2
    row_f1 = b"\x01" + b"\x80\x80\x80" + b"\x00\x00\x00"
    row_f2 = b"\x02" + b"\x00\x00\x00" * 2
    # Row 1 with filter 3 (Avg): prev=(128,128,128). px0: a=0,b=128 -> avg=64, raw=64.
    # px1: a=128,b=128 -> avg=128, raw=0.
    row_f3 = b"\x03" + b"\x40\x40\x40" + b"\x00\x00\x00"
    # Row 1 with filter 4 (Paeth): prev=(128,128,128). px0: a=0,b=128,c=0 -> pr=128, raw=0.
    # px1: a=128,b=128,c=128 -> pr=128, raw=0.
    row_f4 = b"\x04" + b"\x00\x00\x00" * 2

    for second_row in (row_f0, row_f1, row_f2, row_f3, row_f4):
        assert is_blank_image(_build_raw_png(2, 2, 2, row_f0 + second_row), "image/png") is True

    # 3. Non-uniform 2x2 RGB with filter 1 (Sub) and filter 2 (Up) -> False
    non_uniform_f1 = row_f0 + (b"\x01" + b"\x80\x80\x80" + b"\x01\x00\x00")
    non_uniform_f2 = row_f0 + (b"\x02" + b"\x00\x00\x00" + b"\x01\x00\x00")
    assert is_blank_image(_build_raw_png(2, 2, 2, non_uniform_f1), "image/png") is False
    assert is_blank_image(_build_raw_png(2, 2, 2, non_uniform_f2), "image/png") is False

    # 4. 1x1 cases: opaque RGB/RGBA -> False; transparent RGBA -> True
    assert is_blank_image(_build_raw_png(1, 1, 2, b"\x00\xff\xff\xff"), "image/png") is False
    assert is_blank_image(_build_raw_png(1, 1, 6, b"\x00\xff\xff\xff\xff"), "image/png") is False
    assert is_blank_image(_build_raw_png(1, 1, 6, b"\x00\xff\xff\xff\x00"), "image/png") is True

    # 5. JPEG guarantees preserved
    assert is_blank_image(make_jpeg(64, 64, blank=True), "image/jpeg") is True
    assert is_blank_image(make_jpeg(64, 64, blank=False), "image/jpeg") is False
    assert is_blank_image(make_jpeg(1, 1, blank=True), "image/jpeg") is False
