# SPDX-License-Identifier: MIT
"""Regression tests for v0.1.3 (PNG EOF, full JPEG MCU, atomic write, verbose, coords)."""

from __future__ import annotations

import errno
import json
import struct
import subprocess
import sys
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
from ign_cli.images import validate_jpeg_structure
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
    code = """
import struct, zlib
from ign_cli.errors import SchemaChangedError
from ign_cli.images import _is_blank_png, validate_png_structure

def chunk(ct, pl):
    crc = zlib.crc32(ct + pl) & 0xFFFFFFFF
    return struct.pack(">I", len(pl)) + ct + pl + struct.pack(">I", crc)

w = h = 256
ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
raw = (b"\\x00" + b"\\x10\\x20\\x30" * w) * h
comp = zlib.compress(raw)
hdr = b"\\x89PNG\\r\\n\\x1a\\n" + chunk(b"IHDR", ihdr)
iend = chunk(b"IEND", b"")

png_same = hdr + chunk(b"IDAT", comp + b"TRAILING") + iend
try:
    validate_png_structure(png_same)
    raise AssertionError("Expected SchemaChangedError")
except SchemaChangedError:
    pass
assert _is_blank_png(png_same) is True

png_extra = hdr + chunk(b"IDAT", comp) + chunk(b"IDAT", b"EXTRA") + iend
try:
    validate_png_structure(png_extra)
    raise AssertionError("Expected SchemaChangedError")
except SchemaChangedError:
    pass
"""
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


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

    valid_payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "1",
                "properties": {"nameunit": "A", "nationallevelname": "Municipio"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0, 10], [1, 0, 10], [1, 1, 10], [0, 0, 10]]],
                },
            }
        ],
    }

    # Case A: OverflowError on 10**400 -> SCHEMA_CHANGED (7) + cache evicted for recovery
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

    _patch_http(monkeypatch, lambda req: httpx.Response(200, json=valid_payload))
    res_recover_a = runner.invoke(
        main,
        ["bounds", "--name", "A", "--geometry", "--cache-dir", str(cache_dir)],
    )
    assert res_recover_a.exit_code == 0

    # Case B: 10**20 vs 10**20 + 1 in Z (same float, distinct ints) -> open ring + cache evicted
    cache_dir_b = tmp_path / "cache-b"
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
        ["bounds", "--name", "A", "--geometry", "--cache-dir", str(cache_dir_b)],
    )
    assert res_prec.exit_code == 7
    assert json.loads(res_prec.stderr)["error"]["code"] == "SCHEMA_CHANGED"

    _patch_http(monkeypatch, lambda req: httpx.Response(200, json=valid_payload))
    res_recover_b = runner.invoke(
        main,
        ["bounds", "--name", "A", "--geometry", "--cache-dir", str(cache_dir_b)],
    )
    assert res_recover_b.exit_code == 0
