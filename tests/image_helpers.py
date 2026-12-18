# SPDX-License-Identifier: MIT
"""Pure-stdlib minimal structurally valid PNG, JPEG, and TIFF builders for tests."""

from __future__ import annotations

import math
import struct
import zlib


def _png_chunk(ctype: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)


def make_png(width: int = 8, height: int = 8, *, blank: bool = False) -> bytes:
    """Build a minimal structurally valid PNG image (non-uniform unless blank=True)."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    if blank or width * height < 2:
        raw_scanlines = (b"\x00" + b"\xff\xff\xff" * width) * height
    else:
        first_row = b"\x00" + b"\x10\x20\x30" + b"\x40\x50\x60" * (width - 1)
        other_row = b"\x00" + b"\x40\x50\x60" * width
        raw_scanlines = first_row + other_row * (height - 1)
    idat = zlib.compress(raw_scanlines)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def make_jpeg(
    width: int = 8,
    height: int = 8,
    *,
    pad_to: int = 0,
    blank: bool = False,
) -> bytes:
    """Build a minimal structurally valid baseline SOF0 JPEG with valid DQT, DHT, and scan."""
    dqt = b"\xff\xdb\x00\x43\x00" + (b"\x01" * 64)
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    lengths = bytes([1, 1] + [0] * 14)
    dht_payload = b"\x00" + lengths + b"\x00\x01" + b"\x10" + lengths + b"\x00\x01"
    dht = b"\xff\xc4" + struct.pack(">H", len(dht_payload) + 2) + dht_payload
    sos_payload = b"\x01\x01\x00\x00\x3f\x00"
    sos = b"\xff\xda" + struct.pack(">H", len(sos_payload) + 2) + sos_payload
    total_mcus = math.ceil(width / 8) * math.ceil(height / 8)
    if blank:
        scan = b"\x00" * max(2, math.ceil(total_mcus * 2 / 8))
    else:
        scan = b"\x50" + b"\x00" * max(1, math.ceil((total_mcus * 2 + 3) / 8))
    if pad_to > 0:
        base_len = 2 + len(dqt) + len(sof0) + len(dht) + len(sos) + len(scan) + 2
        if pad_to > base_len + 4:
            app0_payload = b"\x00" * (pad_to - base_len - 4)
            app0 = b"\xff\xe0" + struct.pack(">H", len(app0_payload) + 2) + app0_payload
            return b"\xff\xd8" + app0 + dqt + sof0 + dht + sos + scan + b"\xff\xd9"
    return b"\xff\xd8" + dqt + sof0 + dht + sos + scan + b"\xff\xd9"


def make_tiff(width: int = 8, height: int = 8) -> bytes:
    """Build a minimal structurally valid little-endian TIFF image with strip payload."""
    n_entries = 4
    ifd_off = 8
    payload_off = ifd_off + 2 + n_entries * 12 + 4
    pixel_data = b"\x00" * (width * height)
    entries = (
        struct.pack("<HHII", 256, 4, 1, width)
        + struct.pack("<HHII", 257, 4, 1, height)
        + struct.pack("<HHII", 273, 4, 1, payload_off)
        + struct.pack("<HHII", 279, 4, 1, len(pixel_data))
    )
    return (
        b"II*\x00"
        + struct.pack("<I", ifd_off)
        + struct.pack("<H", n_entries)
        + entries
        + struct.pack("<I", 0)
        + pixel_data
    )
