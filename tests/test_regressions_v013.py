# SPDX-License-Identifier: MIT
"""Regression tests for v0.1.3 (PNG EOF, full JPEG MCU, atomic write, verbose, coords)."""

from __future__ import annotations

import errno
import json
import struct
import time
import zlib
from pathlib import Path
from typing import Any

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.cli import main
from ign_cli.config import Config
from ign_cli.errors import SchemaChangedError, UsageError
from ign_cli.http import HttpClient
from ign_cli.images import _is_blank_png, validate_jpeg_structure, validate_png_structure
from ign_cli.output import write_atomic_bytes
from tests.image_helpers import make_jpeg

_ORIG_HTTP_INIT = HttpClient.__init__


def _patch_http(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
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


# --- 1. PNG trailing data after zlib EOF must terminate immediately ---


def test_v013_png_trailing_data_after_zlib_eof_does_not_hang() -> None:
    width, height = 256, 256
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = (b"\x00" + b"\x10\x20\x30" * width) * height
    compressed = zlib.compress(raw)

    # Case A: trailing bytes inside the same IDAT chunk after zlib EOF
    png_same_idat = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed + b"TRAILING_GARBAGE")
        + _png_chunk(b"IEND", b"")
    )
    t0 = time.monotonic()
    with pytest.raises(SchemaChangedError):
        validate_png_structure(png_same_idat)
    assert time.monotonic() - t0 < 1.0
    assert _is_blank_png(png_same_idat) is True

    # Case B: trailing bytes in a second IDAT chunk after zlib EOF
    png_extra_idat = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IDAT", b"EXTRA_CHUNK")
        + _png_chunk(b"IEND", b"")
    )
    t1 = time.monotonic()
    with pytest.raises(SchemaChangedError):
        validate_png_structure(png_extra_idat)
    assert time.monotonic() - t1 < 1.0


# --- 2. Incomplete baseline JPEG keeping EOI rejected across all MCUs ---


def test_v013_incomplete_jpeg_with_eoi_rejected_in_map_and_ortho(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    full_jpeg = make_jpeg(256, 256, blank=False)
    # Truncate scan data to half while keeping valid EOI marker at the end
    incomplete_jpeg = full_jpeg[: len(full_jpeg) // 2] + b"\xff\xd9"

    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(incomplete_jpeg)

    # Also verify on a truncated copy of the real ortho asset if present
    real_jpg = Path(__file__).resolve().parent.parent / "docs" / "assets" / "ortho-madrid-2020.jpg"
    if real_jpg.exists():
        real_bytes = real_jpg.read_bytes()
        truncated_real = real_bytes[: len(real_bytes) // 2] + b"\xff\xd9"
        with pytest.raises(SchemaChangedError):
            validate_jpeg_structure(truncated_real)

    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(
            200, headers={"Content-Type": "image/jpeg"}, content=incomplete_jpeg
        ),
    )
    runner = CliRunner()

    out_file = tmp_path / "ortho.jpg"
    sentinel = b"keep-me"
    out_file.write_bytes(sentinel)

    res_ortho = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-3.72,40.40,-3.68,40.43",
            "--size",
            "256x256",
            "--out",
            str(out_file),
            "--force",
        ],
    )
    assert res_ortho.exit_code == 7
    assert json.loads(res_ortho.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_file.read_bytes() == sentinel

    res_map = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-3.72,40.40,-3.68,40.43",
            "--size",
            "256x256",
            "--image-format",
            "jpeg",
            "--out",
            str(tmp_path / "map.jpg"),
        ],
    )
    assert res_map.exit_code == 7
    assert json.loads(res_map.stderr)["error"]["code"] == "SCHEMA_CHANGED"


# --- 3. Strict exclusive atomic write refuses unsupported hard-link filesystems ---


def test_v013_write_atomic_bytes_rejects_non_atomic_fs_without_force(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "strict.bin"

    def _unsupported_link(src: Path, dst: Path) -> None:
        raise OSError(errno.EOPNOTSUPP, "Operation not supported")

    monkeypatch.setattr("ign_cli.output.os.link", _unsupported_link)

    with pytest.raises(UsageError):
        write_atomic_bytes(target, b"payload", force=False)

    assert not target.exists()
    assert list(tmp_path.glob(".ign-cli-*")) == []


# --- 4. --verbose records HTTP 200 diagnostics even when validator fails ---


def test_v013_verbose_records_diagnostics_on_http_200_schema_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(
            200, headers={"Content-Type": "text/html"}, content=b"<html>oops</html>"
        ),
    )
    runner = CliRunner()
    res = runner.invoke(
        main,
        ["--verbose", "--no-cache", "elevation", "--lat", "36.84", "--lon", "-2.46"],
    )
    assert res.exit_code == 7
    err_payload = json.loads(res.stderr)
    assert err_payload["error"]["code"] == "SCHEMA_CHANGED"
    assert len(err_payload["diagnostics"]) == 1
    assert err_payload["diagnostics"][0]["http_status"] == 200


# --- 5. Huge GeoJSON coordinates (OverflowError & large integer Z precision) ---


def test_v013_bounds_huge_coordinates_and_z_precision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache_dir = tmp_path / "cache"
    runner = CliRunner()

    # Case A: OverflowError on 10**400 -> SCHEMA_CHANGED (7) + cache not poisoned
    huge_payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "1",
                "properties": {"nameunit": "A", "nationallevelname": "Municipio"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[0, 0, 10**400], [1, 0, 0], [1, 1, 0], [0, 0, 10**400]]
                    ],
                },
            }
        ],
    }
    _patch_http(monkeypatch, lambda req: httpx.Response(200, json=huge_payload))
    res_overflow = runner.invoke(
        main,
        ["bounds", "--name", "A", "--geometry", "--cache-dir", str(cache_dir)],
    )
    assert res_overflow.exit_code == 7
    assert json.loads(res_overflow.stderr)["error"]["code"] == "SCHEMA_CHANGED"

    # Case B: 10**20 vs 10**20 + 1 in Z (same float, distinct ints) -> rejected as open ring
    precision_payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "1",
                "properties": {"nameunit": "A", "nationallevelname": "Municipio"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[0, 0, 10**20], [1, 0, 10], [1, 1, 10], [0, 0, 10**20 + 1]]
                    ],
                },
            }
        ],
    }
    _patch_http(monkeypatch, lambda req: httpx.Response(200, json=precision_payload))
    res_prec = runner.invoke(
        main,
        ["bounds", "--name", "A", "--geometry", "--no-cache"],
    )
    assert res_prec.exit_code == 7
    assert json.loads(res_prec.stderr)["error"]["code"] == "SCHEMA_CHANGED"
