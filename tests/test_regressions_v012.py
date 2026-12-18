# SPDX-License-Identifier: MIT
"""Regression tests for v0.1.2 (image integrity, atomic writes, cache, pagination, verbose)."""

from __future__ import annotations

import json
import os
import struct
import zlib
from pathlib import Path
from typing import Any

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.cache import DiskCache
from ign_cli.cli import main
from ign_cli.config import Config
from ign_cli.errors import UsageError
from ign_cli.http import HttpClient, is_blank_image, validate_jpeg_structure, validate_png_structure
from ign_cli.output import write_atomic_bytes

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


def _make_corrupt_idat_png(width: int = 8, height: int = 8) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", b"not-valid-zlib-stream")
        + _png_chunk(b"IEND", b"")
    )


def _make_empty_sos_jpeg(width: int = 8, height: int = 8) -> bytes:
    dqt = b"\xff\xdb\x00\x43\x00" + (b"\x01" * 64)
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    lengths = bytes([1, 1] + [0] * 14)
    dht_payload = b"\x00" + lengths + b"\x00\x01" + b"\x10" + lengths + b"\x00\x01"
    dht = b"\xff\xc4" + struct.pack(">H", len(dht_payload) + 2) + dht_payload
    sos_payload = b"\x01\x01\x00\x00\x3f\x00"
    sos = b"\xff\xda" + struct.pack(">H", len(sos_payload) + 2) + sos_payload
    return b"\xff\xd8" + dqt + sof0 + dht + sos + b"\xff\xd9"


def _make_indexed_png(
    width: int,
    height: int,
    raw_scanlines: bytes,
    palette: bytes,
    trns: bytes | None = None,
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    parts = [b"\x89PNG\r\n\x1a\n", _png_chunk(b"IHDR", ihdr), _png_chunk(b"PLTE", palette)]
    if trns is not None:
        parts.append(_png_chunk(b"tRNS", trns))
    parts.append(_png_chunk(b"IDAT", zlib.compress(raw_scanlines)))
    parts.append(_png_chunk(b"IEND", b""))
    return b"".join(parts)


# --- 1. Corrupt PNG & JPEG rejected with SCHEMA_CHANGED (7) ---


def test_v012_corrupt_png_rejected_in_map_and_ortho_preserving_force(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    corrupt_png = _make_corrupt_idat_png(8, 8)
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, headers={"Content-Type": "image/png"}, content=corrupt_png),
    )
    runner = CliRunner()

    # ign map without existing file -> exit 7, no file created
    out_new = tmp_path / "new.png"
    res_map = runner.invoke(
        main,
        ["map", "--bbox", "-2.5,36.8,-2.4,36.9", "--size", "8x8", "--out", str(out_new)],
    )
    assert res_map.exit_code == 7
    assert res_map.stdout == ""
    assert json.loads(res_map.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert not out_new.exists()

    # ign map --force -> exit 7, existing file preserved
    out_existing = tmp_path / "existing.png"
    sentinel = b"keep-original-map"
    out_existing.write_bytes(sentinel)
    res_force = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "8x8",
            "--out",
            str(out_existing),
            "--force",
        ],
    )
    assert res_force.exit_code == 7
    assert json.loads(res_force.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_existing.read_bytes() == sentinel

    # ign ortho --image-format png -> exit 7 (never internal error 1)
    res_ortho = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "8x8",
            "--image-format",
            "png",
            "--out",
            str(tmp_path / "ortho.png"),
        ],
    )
    assert res_ortho.exit_code == 7
    assert json.loads(res_ortho.stderr)["error"]["code"] == "SCHEMA_CHANGED"


def test_v012_corrupt_or_empty_jpeg_rejected_with_schema_changed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_sos_jpeg = _make_empty_sos_jpeg(8, 8)
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(
            200, headers={"Content-Type": "image/jpeg"}, content=empty_sos_jpeg
        ),
    )
    runner = CliRunner()

    res_map = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "8x8",
            "--image-format",
            "jpeg",
            "--out",
            str(tmp_path / "bad.jpg"),
        ],
    )
    assert res_map.exit_code == 7
    assert json.loads(res_map.stderr)["error"]["code"] == "SCHEMA_CHANGED"

    res_ortho = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "8x8",
            "--image-format",
            "jpeg",
            "--out",
            str(tmp_path / "ortho.jpg"),
        ],
    )
    assert res_ortho.exit_code == 7
    assert json.loads(res_ortho.stderr)["error"]["code"] == "SCHEMA_CHANGED"


def test_v012_real_docs_assets_validate_when_present() -> None:
    assets_dir = Path(__file__).resolve().parent.parent / "docs" / "assets"
    if not assets_dir.is_dir():
        pytest.skip("docs/assets not included in isolated sdist")

    png_path = assets_dir / "map-madrid.png"
    if png_path.exists():
        data = png_path.read_bytes()
        assert validate_png_structure(data) == (600, 400)
        assert is_blank_image(data, "image/png") is False

    for jpg_name in ("ortho-madrid-1956.jpg", "ortho-madrid-2020.jpg"):
        jpg_path = assets_dir / jpg_name
        if jpg_path.exists():
            data = jpg_path.read_bytes()
            assert validate_jpeg_structure(data) == (600, 400)
            assert is_blank_image(data, "image/jpeg") is False


# --- 2. Indexed PNG with tRNS transparency ---


def test_v012_indexed_png_trns_transparent_detected_as_blank(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    palette = b"\xff\x00\x00\x00\xff\x00\x00\x00\xff"
    # Palette indices 0 and 1 are both transparent (alpha=0), index 2 is opaque (alpha=255)
    trns = b"\x00\x00\xff"

    # 2x2 using indices 0 and 1 -> all transparent even though indices differ
    trans_png = _make_indexed_png(2, 2, b"\x00\x00\x01\x00\x01\x00", palette, trns)
    assert validate_png_structure(trans_png) == (2, 2)
    assert is_blank_image(trans_png, "image/png") is True

    # 1x1 transparent indexed PNG -> blank
    trans_1x1 = _make_indexed_png(1, 1, b"\x00\x00", palette, trns)
    assert is_blank_image(trans_1x1, "image/png") is True

    # 2x2 with an opaque pixel (index 2) -> NOT blank
    opaque_png = _make_indexed_png(2, 2, b"\x00\x00\x02\x00\x01\x00", palette, trns)
    assert is_blank_image(opaque_png, "image/png") is False

    # Verify ortho rejects trans_png with NO_DATA (exit 3)
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, headers={"Content-Type": "image/png"}, content=trans_png),
    )
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "2x2",
            "--image-format",
            "png",
            "--out",
            str(tmp_path / "empty.png"),
        ],
    )
    assert res.exit_code == 3
    assert json.loads(res.stderr)["error"]["code"] == "NO_DATA"


# --- 3. Exclusive atomic write without --force (TOCTOU race) ---


def test_v012_write_atomic_bytes_exclusive_prevents_concurrent_overwrite(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "race.bin"
    orig_fsync = os.fsync

    def _race_fsync(fd: int) -> None:
        orig_fsync(fd)
        if not target.exists():
            target.write_bytes(b"concurrent-writer")

    monkeypatch.setattr("ign_cli.output.os.fsync", _race_fsync)

    with pytest.raises(UsageError):
        write_atomic_bytes(target, b"our-payload", force=False)
    assert target.read_bytes() == b"concurrent-writer"

    # With force=True it is allowed to overwrite
    assert write_atomic_bytes(target, b"forced-payload", force=True) == 14
    assert target.read_bytes() == b"forced-payload"


# --- 4. --no-cache never deletes existing cache entries ---


def test_v012_no_cache_preserves_existing_cache_on_schema_error(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    url = "https://api-processes.idee.es/test"
    params = {"q": "ok"}

    # Step 1: populate cache with a valid JSON response
    with HttpClient(
        Config.from_options(cache_dir=cache_dir, no_cache=False, retries=0),
        cache=DiskCache(cache_dir, enabled=True),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": 1})),
    ) as client_ok:
        data1, resp1 = client_ok.get_json(url, params=params, cache_ttl_s=3600)
        assert data1 == {"ok": 1}
        assert resp1.cached is False

    # Step 2: invoke with --no-cache receiving invalid schema -> must NOT delete cached entry
    with HttpClient(
        Config.from_options(cache_dir=cache_dir, no_cache=True, retries=0),
        cache=DiskCache(cache_dir, enabled=False),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text="<html>broken</html>")),
    ) as client_nocache:
        with pytest.raises(Exception) as exc_info:
            client_nocache.get_json(url, params=params, cache_ttl_s=3600)
        assert exc_info.value.__class__.__name__ == "SchemaChangedError"

    # Step 3: cache still serves the original valid entry without hitting network
    with HttpClient(
        Config.from_options(cache_dir=cache_dir, no_cache=False, retries=0),
        cache=DiskCache(cache_dir, enabled=True),
        transport=httpx.MockTransport(
            lambda req: pytest.fail("Should have been served from preserved cache")
        ),
    ) as client_hit:
        data2, resp2 = client_hit.get_json(url, params=params, cache_ttl_s=3600)
        assert data2 == {"ok": 1}
        assert resp2.cached is True


# --- 5. bounds pagination up to 200 with --geometry and loop cache eviction ---


def test_v012_bounds_geometry_max_features_200_succeeds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def _make_page(page_idx: int) -> dict[str, Any]:
        feats = []
        for j in range(5):
            idx = page_idx * 5 + j
            feats.append(
                {
                    "type": "Feature",
                    "id": str(idx + 1),
                    "properties": {"nameunit": f"Unit {idx}", "nationallevelname": "Municipio"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]],
                    },
                }
            )
        links = []
        if page_idx < 39:
            next_off = (page_idx + 1) * 5
            links.append(
                {
                    "rel": "next",
                    "href": (
                        "https://api-features.ign.es/collections/administrativeunit/items"
                        f"?offset={next_off}"
                    ),
                }
            )
        return {"type": "FeatureCollection", "features": feats, "links": links}

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params.get("offset", "0"))
        return httpx.Response(200, json=_make_page(offset // 5))

    _patch_http(monkeypatch, handler)
    out_file = tmp_path / "200.geojson"
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "bounds",
            "--bbox",
            "-4,39,-2,41",
            "--geometry",
            "--max-features",
            "200",
            "--out",
            str(out_file),
            "--no-cache",
        ],
    )
    assert res.exit_code == 0, res.stderr
    payload = json.loads(res.stdout)
    assert payload["results"][0]["features"] == 200
    fc = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(fc["features"]) == 200


def test_v012_bounds_pagination_loop_evicts_poisoned_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache_dir = tmp_path / "cache"
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            return httpx.Response(
                200,
                json={
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "id": "1",
                            "properties": {"nameunit": "A", "nationallevelname": "Municipio"},
                        }
                    ],
                    "links": [{"rel": "next", "href": str(request.url)}],
                },
            )
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "id": "1",
                        "properties": {"nameunit": "A", "nationallevelname": "Municipio"},
                    }
                ],
                "links": [],
            },
        )

    _patch_http(monkeypatch, handler)
    runner = CliRunner()

    res1 = runner.invoke(
        main,
        ["bounds", "--name", "A", "--cache-dir", str(cache_dir)],
    )
    assert res1.exit_code == 7
    assert json.loads(res1.stderr)["error"]["code"] == "SCHEMA_CHANGED"

    # Second call must NOT be stuck on cached loop; server recovered -> succeeds
    res2 = runner.invoke(
        main,
        ["bounds", "--name", "A", "--cache-dir", str(cache_dir)],
    )
    assert res2.exit_code == 0, res2.stderr
    assert json.loads(res2.stdout)["ok"] is True


# --- 6. 3D GeoJSON polygon rings ---


def test_v012_bounds_3d_rings_validate_z_coordinate(monkeypatch: pytest.MonkeyPatch) -> None:
    def _feat_with_ring(ring: list[list[float]]) -> dict[str, Any]:
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": "1",
                    "properties": {"nameunit": "A", "nationallevelname": "Municipio"},
                    "geometry": {"type": "Polygon", "coordinates": [ring]},
                }
            ],
        }

    runner = CliRunner()

    # Closed 3D ring -> OK
    closed_3d = [[0, 0, 10], [1, 0, 10], [1, 1, 15], [0, 0, 10]]
    _patch_http(monkeypatch, lambda req: httpx.Response(200, json=_feat_with_ring(closed_3d)))
    res_ok = runner.invoke(main, ["bounds", "--name", "A", "--geometry", "--no-cache"])
    assert res_ok.exit_code == 0

    # Open 3D ring (Z differs at endpoints) -> exit 7 SCHEMA_CHANGED
    open_z = [[0, 0, 10], [1, 0, 10], [1, 1, 15], [0, 0, 20]]
    _patch_http(monkeypatch, lambda req: httpx.Response(200, json=_feat_with_ring(open_z)))
    res_bad = runner.invoke(main, ["bounds", "--name", "A", "--geometry", "--no-cache"])
    assert res_bad.exit_code == 7
    assert json.loads(res_bad.stderr)["error"]["code"] == "SCHEMA_CHANGED"


# --- 7. --verbose and --quiet JSON diagnostics ---


def test_v012_verbose_and_quiet_json_diagnostics(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = CliRunner()

    # Success with --verbose -> stdout valid JSON, stderr valid JSON {"diagnostics": [...]}
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, json={"id": "GetElevacion", "values": [17.26]}),
    )
    res_ok = runner.invoke(
        main,
        ["--verbose", "--no-cache", "elevation", "--lat", "36.84", "--lon", "-2.46"],
    )
    assert res_ok.exit_code == 0
    assert json.loads(res_ok.stdout)["ok"] is True
    diag_payload = json.loads(res_ok.stderr)
    assert isinstance(diag_payload["diagnostics"], list)
    assert len(diag_payload["diagnostics"]) == 1
    assert diag_payload["diagnostics"][0]["http_status"] == 200

    # Success with --verbose --quiet -> stderr empty
    res_quiet = runner.invoke(
        main,
        ["--verbose", "--quiet", "--no-cache", "elevation", "--lat", "36.84", "--lon", "-2.46"],
    )
    assert res_quiet.exit_code == 0
    assert json.loads(res_quiet.stdout)["ok"] is True
    assert res_quiet.stderr == ""

    # Error with --verbose -> single JSON on stderr with error + diagnostics
    _patch_http(monkeypatch, lambda req: httpx.Response(500, text="boom"))
    res_err = runner.invoke(
        main,
        [
            "--verbose",
            "--no-cache",
            "--retries",
            "0",
            "elevation",
            "--lat",
            "36.84",
            "--lon",
            "-2.46",
        ],
    )
    assert res_err.exit_code == 5
    err_payload = json.loads(res_err.stderr)
    assert err_payload["error"]["code"] == "UPSTREAM_ERROR"
    assert len(err_payload["diagnostics"]) == 1
    assert err_payload["diagnostics"][0]["http_status"] == 500

    # Error with --verbose --quiet -> single JSON on stderr with error, no diagnostics
    res_err_quiet = runner.invoke(
        main,
        [
            "--verbose",
            "--quiet",
            "--no-cache",
            "--retries",
            "0",
            "elevation",
            "--lat",
            "36.84",
            "--lon",
            "-2.46",
        ],
    )
    assert res_err_quiet.exit_code == 5
    err_quiet_payload = json.loads(res_err_quiet.stderr)
    assert err_quiet_payload["error"]["code"] == "UPSTREAM_ERROR"
    assert "diagnostics" not in err_quiet_payload
