# SPDX-License-Identifier: MIT
"""Regression tests for v0.1.4 (multi-scan JPEG, Huffman bounds, RST marker validation)."""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from typing import Any

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.cli import main
from ign_cli.config import Config
from ign_cli.errors import SchemaChangedError
from ign_cli.http import HttpClient
from ign_cli.images import is_blank_image, validate_jpeg_structure

_ORIG_HTTP_INIT = HttpClient.__init__


def _patch_http(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    transport = httpx.MockTransport(handler)

    def _patched_init(self: HttpClient, config: Config, **kwargs: Any) -> None:
        kwargs["transport"] = transport
        kwargs["sleep_fn"] = lambda _: None
        _ORIG_HTTP_INIT(self, config, **kwargs)

    monkeypatch.setattr(HttpClient, "__init__", _patched_init)


def _std_dqt() -> bytes:
    return b"\xff\xdb\x00\x43\x00" + (b"\x01" * 64)


def _std_dht() -> bytes:
    lengths = bytes([1, 1] + [0] * 14)
    dht_payload = b"\x00" + lengths + b"\x00\x01" + b"\x10" + lengths + b"\x00\x01"
    return b"\xff\xc4" + struct.pack(">H", len(dht_payload) + 2) + dht_payload


def _make_multiscan_jpeg(
    width: int,
    height: int,
    *,
    truncate_last_scan: bool = False,
    scan_cids: tuple[int, ...] = (1, 2, 3),
    non_uniform_cids: tuple[int, ...] = (),
) -> bytes:
    """Build a 3-component (Y 2x2, Cb 1x1, Cr 1x1) non-interleaved multi-scan baseline JPEG."""
    dqt = _std_dqt()
    sof0_payload = (
        struct.pack(">BHHB", 8, height, width, 3)
        + b"\x01\x22\x00"
        + b"\x02\x11\x00"
        + b"\x03\x11\x00"
    )
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    dht = _std_dht()

    def _scan_for_blocks(
        cid: int, n_blocks: int, *, truncate: bool = False, non_uniform: bool = False
    ) -> bytes:
        sos_payload = struct.pack(">BBBBBB", 1, cid, 0x00, 0, 63, 0)
        sos = b"\xff\xda" + struct.pack(">H", len(sos_payload) + 2) + sos_payload
        if truncate:
            return sos + b"\x00"
        if non_uniform:
            return sos + b"\x50" + (b"\x00" * max(1, math.ceil((n_blocks * 2 + 3) / 8)))
        return sos + (b"\x00" * max(1, math.ceil(n_blocks * 2 / 8)))

    y_blocks = math.ceil(width / 8) * math.ceil(height / 8)
    cb_w = math.ceil(width / 2)
    cb_h = math.ceil(height / 2)
    c_blocks = math.ceil(cb_w / 8) * math.ceil(cb_h / 8)
    block_counts = {1: y_blocks, 2: c_blocks, 3: c_blocks}

    scans = [
        _scan_for_blocks(
            cid,
            block_counts[cid],
            truncate=(truncate_last_scan and idx == len(scan_cids) - 1),
            non_uniform=(cid in non_uniform_cids),
        )
        for idx, cid in enumerate(scan_cids)
    ]
    return b"\xff\xd8" + dqt + sof0 + dht + b"".join(scans) + b"\xff\xd9"


def _make_rst_jpeg(
    width: int = 32,
    height: int = 8,
    *,
    dri: int = 1,
    rst_markers: list[int] | None = None,
) -> bytes:
    """Build a 1-component baseline JPEG with DRI and explicit RST markers."""
    dqt = _std_dqt()
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    dht = _std_dht()
    dri_seg = b"\xff\xdd\x00\x04" + struct.pack(">H", dri)
    sos_payload = struct.pack(">BBBBBB", 1, 1, 0x00, 0, 63, 0)
    sos = b"\xff\xda" + struct.pack(">H", len(sos_payload) + 2) + sos_payload

    total_mcus = math.ceil(width / 8) * math.ceil(height / 8)
    markers = (
        [0xD0 + (i % 8) for i in range(total_mcus - 1)]
        if rst_markers is None
        else rst_markers
    )
    parts = [b"\xff\xd8", dqt, sof0, dht, dri_seg, sos, b"\x00"]
    for m in markers:
        parts.append(bytes([0xFF, m]))
        parts.append(b"\x00")
    parts.append(b"\xff\xd9")
    return b"".join(parts)


def test_v014_multiscan_baseline_jpeg_valid_129x129_and_truncated_128x128(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    valid_129 = _make_multiscan_jpeg(129, 129, truncate_last_scan=False)
    assert validate_jpeg_structure(valid_129) == (129, 129)

    bad_128 = _make_multiscan_jpeg(128, 128, truncate_last_scan=True)
    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(bad_128)

    runner = CliRunner()
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=valid_129),
    )
    res_ok = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "129x129",
            "--image-format",
            "jpeg",
            "--out",
            str(tmp_path / "ok129.jpg"),
        ],
    )
    assert res_ok.exit_code == 0

    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=bad_128),
    )
    res_bad = runner.invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "128x128",
            "--image-format",
            "jpeg",
            "--out",
            str(tmp_path / "bad128.jpg"),
        ],
    )
    assert res_bad.exit_code == 7
    assert json.loads(res_bad.stderr)["error"]["code"] == "SCHEMA_CHANGED"


def test_v014_invalid_huffman_table_returns_schema_changed_7(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dqt = _std_dqt()
    sof0_payload = struct.pack(">BHHB", 8, 8, 8, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    # 3 codes of bit length 1 (impossible in Huffman, overflows 1-bit space)
    bad_lengths = bytes([3] + [0] * 15)
    dht_payload = b"\x00" + bad_lengths + b"\x00\x01\x02"
    dht = b"\xff\xc4" + struct.pack(">H", len(dht_payload) + 2) + dht_payload
    sos = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00"
    bad_jpeg = b"\xff\xd8" + dqt + sof0 + dht + sos + b"\x00\xff\xd9"

    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(bad_jpeg)

    out_file = tmp_path / "keep.jpg"
    out_file.write_bytes(b"sentinel")
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=bad_jpeg),
    )
    runner = CliRunner()
    res = runner.invoke(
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
            str(out_file),
            "--force",
        ],
    )
    assert res.exit_code == 7
    assert json.loads(res.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_file.read_bytes() == b"sentinel"


def test_v014_missing_dqt_rejected_in_map_and_ortho(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sof0_payload = struct.pack(">BHHB", 8, 8, 8, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    dht = _std_dht()
    sos = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00"
    no_dqt_jpeg = b"\xff\xd8" + sof0 + dht + sos + b"\x50\x00\xff\xd9"

    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(no_dqt_jpeg)

    # Also strip DQT segments from a copy of the real ortho asset if present
    real_jpg = Path(__file__).resolve().parent.parent / "docs" / "assets" / "ortho-madrid-2020.jpg"
    if real_jpg.exists():
        raw = real_jpg.read_bytes()
        # Rebuild without DQT (0xFFDB) segments before SOS
        stripped = bytearray(raw[:2])
        p = 2
        while p < len(raw):
            if raw[p : p + 2] == b"\xff\xda":
                stripped.extend(raw[p:])
                break
            seglen = struct.unpack(">H", raw[p + 2 : p + 4])[0]
            if raw[p + 1] != 0xDB:
                stripped.extend(raw[p : p + 2 + seglen])
            p += 2 + seglen
        with pytest.raises(SchemaChangedError):
            validate_jpeg_structure(bytes(stripped))

    out_file = tmp_path / "keep.jpg"
    out_file.write_bytes(b"sentinel")
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(
            200, headers={"Content-Type": "image/jpeg"}, content=no_dqt_jpeg
        ),
    )
    runner = CliRunner()
    res = runner.invoke(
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
            str(out_file),
            "--force",
        ],
    )
    assert res.exit_code == 7
    assert json.loads(res.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_file.read_bytes() == b"sentinel"


def test_v014_multiscan_missing_or_duplicate_component_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    missing_cr = _make_multiscan_jpeg(16, 16, scan_cids=(1, 2))
    duplicate_cb = _make_multiscan_jpeg(16, 16, scan_cids=(1, 2, 2))

    for bad_jpg in (missing_cr, duplicate_cb):
        with pytest.raises(SchemaChangedError):
            validate_jpeg_structure(bad_jpg)

    out_file = tmp_path / "keep.jpg"
    out_file.write_bytes(b"sentinel")
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=missing_cr),
    )
    res = CliRunner().invoke(
        main,
        [
            "map",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "16x16",
            "--image-format",
            "jpeg",
            "--out",
            str(out_file),
            "--force",
        ],
    )
    assert res.exit_code == 7
    assert json.loads(res.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_file.read_bytes() == b"sentinel"


def test_v014_multiscan_blank_detection_and_rst_outside_scan() -> None:
    uniform_3scan = _make_multiscan_jpeg(16, 16, scan_cids=(1, 2, 3), non_uniform_cids=())
    assert is_blank_image(uniform_3scan, "image/jpeg") is True

    chroma_var_3scan = _make_multiscan_jpeg(16, 16, scan_cids=(1, 2, 3), non_uniform_cids=(2,))
    assert is_blank_image(chroma_var_3scan, "image/jpeg") is False

    # RST0 marker placed before SOS (outside any scan) must fail with SchemaChangedError
    rst_before_sos = (
        b"\xff\xd8"
        + _std_dqt()
        + b"\xff\xd0"
        + b"\xff\xc0\x00\x0b\x08\x00\x08\x00\x08\x01\x01\x11\x00"
        + _std_dht()
        + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9"
    )
    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(rst_before_sos)


@pytest.mark.parametrize(
    "malformed_jpeg",
    [
        # 1. Reserved all-ones 1-bit Huffman code (2 codes of length 1: 0 and 1)
        (
            b"\xff\xd8"
            + _std_dqt()
            + b"\xff\xc0\x00\x0b\x08\x00\x08\x00\x08\x01\x01\x11\x00"
            + b"\xff\xc4\x00\x15\x00"
            + bytes([2] + [0] * 15)
            + b"\x00\x01"
            + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9"
        ),
        # 2. Baseline SOF0 with 12-bit precision (invalid for baseline)
        (
            b"\xff\xd8"
            + _std_dqt()
            + b"\xff\xc0\x00\x0b\x0c\x00\x08\x00\x08\x01\x01\x11\x00"
            + _std_dht()
            + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9"
        ),
        # 3. Duplicate component ID in SOF0 (cid=1 twice)
        (
            b"\xff\xd8"
            + _std_dqt()
            + b"\xff\xc0\x00\x0e\x08\x00\x08\x00\x08\x02\x01\x11\x00\x01\x11\x00"
            + _std_dht()
            + b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9"
        ),
    ],
)
def test_v014_malformed_jpeg_headers_rejected_with_force_preserved(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    malformed_jpeg: bytes,
) -> None:
    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(malformed_jpeg)

    out_file = tmp_path / "keep.jpg"
    out_file.write_bytes(b"sentinel")
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(
            200, headers={"Content-Type": "image/jpeg"}, content=malformed_jpeg
        ),
    )
    res = CliRunner().invoke(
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
            str(out_file),
            "--force",
        ],
    )
    assert res.exit_code == 7
    assert json.loads(res.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_file.read_bytes() == b"sentinel"


def test_v014_rst_marker_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Valid 32x8 (4 MCUs) with DRI=1 and RST0, RST1, RST2
    valid_rst = _make_rst_jpeg(32, 8, dri=1, rst_markers=[0xD0, 0xD1, 0xD2])
    assert validate_jpeg_structure(valid_rst) == (32, 8)

    # Unexpected RST when DRI=0
    rst_without_dri = _make_rst_jpeg(32, 8, dri=0, rst_markers=[0xD0])
    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(rst_without_dri)

    # Out-of-order RST sequence (RST1 instead of RST0)
    wrong_seq = _make_rst_jpeg(32, 8, dri=1, rst_markers=[0xD1, 0xD2, 0xD3])
    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(wrong_seq)

    # Extra RST marker beyond expected count
    extra_rst = _make_rst_jpeg(32, 8, dri=1, rst_markers=[0xD0, 0xD1, 0xD2, 0xD3])
    with pytest.raises(SchemaChangedError):
        validate_jpeg_structure(extra_rst)

    out_file = tmp_path / "keep.jpg"
    out_file.write_bytes(b"sentinel")
    _patch_http(
        monkeypatch,
        lambda req: httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=extra_rst),
    )
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "ortho",
            "--bbox",
            "-2.5,36.8,-2.4,36.9",
            "--size",
            "32x8",
            "--out",
            str(out_file),
            "--force",
        ],
    )
    assert res.exit_code == 7
    assert json.loads(res.stderr)["error"]["code"] == "SCHEMA_CHANGED"
    assert out_file.read_bytes() == b"sentinel"
