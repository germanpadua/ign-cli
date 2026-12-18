# SPDX-License-Identifier: MIT
"""Pure-stdlib structural image validation (PNG/JPEG/TIFF) and blank-tile detection."""

from __future__ import annotations

import math
import struct
import zlib

from ign_cli.errors import SchemaChangedError

_MAX_IMAGE_DIM = 65535
_JPEG_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)


def detect_image_mime(data: bytes) -> str | None:
    """Detect PNG, JPEG, or TIFF MIME type from magic bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    return None


def validate_png_structure(data: bytes) -> tuple[int, int]:
    """Validate PNG signature, CRC-checked chunks, IHDR, IDAT, and IEND."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33:
        raise SchemaChangedError("PNG truncado o con firma inválida.")
    pos = 8
    width = 0
    height = 0
    has_ihdr = False
    has_idat = False
    has_iend = False
    chunks = 0

    while pos + 12 <= len(data) and chunks < 4096:
        chunks += 1
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        data_start = pos + 8
        data_end = data_start + length
        if data_end + 4 > len(data):
            raise SchemaChangedError("Chunk PNG truncado fuera de los límites del fichero.")
        payload = data[data_start:data_end]
        expected_crc = struct.unpack(">I", data[data_end : data_end + 4])[0]
        actual_crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise SchemaChangedError(f"CRC inválido en chunk PNG {ctype!r}.")

        if not has_ihdr:
            if ctype != b"IHDR" or length != 13:
                raise SchemaChangedError("El primer chunk PNG debe ser IHDR de 13 bytes.")
            width, height = struct.unpack(">II", payload[:8])
            if not (1 <= width <= _MAX_IMAGE_DIM and 1 <= height <= _MAX_IMAGE_DIM):
                raise SchemaChangedError(f"Dimensiones PNG inválidas: {width}x{height}.")
            has_ihdr = True
        elif ctype == b"IDAT":
            if length > 0:
                has_idat = True
        elif ctype == b"IEND":
            if length != 0:
                raise SchemaChangedError("Chunk IEND PNG con longitud no nula.")
            has_iend = True
            pos = data_end + 4
            break

        pos = data_end + 4

    if not (has_ihdr and has_idat and has_iend):
        raise SchemaChangedError("Estructura PNG incompleta (falta IHDR, IDAT o IEND).")
    return int(width), int(height)


def validate_jpeg_structure(data: bytes) -> tuple[int, int]:
    """Validate JPEG SOI, SOF dimensions, SOS scan, and EOI marker."""
    if len(data) < 16 or data[:2] != b"\xff\xd8":
        raise SchemaChangedError("JPEG truncado o sin marcador SOI.")
    pos = 2
    width = 0
    height = 0
    has_sof = False
    has_sos = False
    segments = 0

    while pos + 2 <= len(data) and segments < 4096:
        segments += 1
        if data[pos] != 0xFF:
            raise SchemaChangedError("Marcador JPEG inválido antes de SOS.")
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker == 0x00 or marker == 0xD8 or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xD9:
            break
        if pos + 2 > len(data):
            raise SchemaChangedError("Segmento JPEG truncado.")
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > len(data):
            raise SchemaChangedError("Longitud de segmento JPEG fuera de límites.")
        if marker in _JPEG_SOF_MARKERS:
            if seg_len < 7:
                raise SchemaChangedError("Segmento SOF JPEG truncado.")
            height, width = struct.unpack(">HH", data[pos + 3 : pos + 7])
            if not (1 <= width <= _MAX_IMAGE_DIM and 1 <= height <= _MAX_IMAGE_DIM):
                raise SchemaChangedError(f"Dimensiones JPEG inválidas: {width}x{height}.")
            has_sof = True
        if marker == 0xDA:
            has_sos = True
            scan_start = pos + seg_len
            if scan_start >= len(data) - 1:
                raise SchemaChangedError("JPEG truncado tras SOS.")
            eoi_idx = data.rfind(b"\xff\xd9")
            if eoi_idx < scan_start:
                raise SchemaChangedError("JPEG sin marcador EOI tras los datos de imagen.")
            break
        pos += seg_len

    if not (has_sof and has_sos):
        raise SchemaChangedError("Estructura JPEG incompleta (falta SOF o SOS).")
    return int(width), int(height)


def _read_tiff_uint_array(
    data: bytes,
    endian: str,
    typ: int,
    count: int,
    raw_val: bytes,
) -> list[int]:
    if count <= 0 or count > 65536:
        raise SchemaChangedError("Conteo de entradas TIFF fuera de rango.")
    fmt_char = {3: "H", 4: "I"}.get(typ)
    if fmt_char is None:
        raise SchemaChangedError(f"Tipo TIFF no soportado para offsets/tamaños: {typ}.")
    elem_size = 2 if typ == 3 else 4
    total_bytes = count * elem_size
    if total_bytes <= 4:
        return [
            int(struct.unpack(endian + fmt_char, raw_val[i * elem_size : (i + 1) * elem_size])[0])
            for i in range(count)
        ]
    val_off = struct.unpack(endian + "I", raw_val)[0]
    if val_off + total_bytes > len(data):
        raise SchemaChangedError("Array TIFF fuera de los límites del fichero.")
    return [
        int(v)
        for v in struct.unpack(
            endian + fmt_char * count, data[val_off : val_off + total_bytes]
        )
    ]


def validate_tiff_structure(data: bytes) -> tuple[int, int]:
    """Validate TIFF header, IFD bounds, dimensions, and strip/tile payload bounds."""
    if len(data) < 16 or data[:4] not in (b"II*\x00", b"MM\x00*"):
        raise SchemaChangedError("TIFF truncado o con cabecera inválida.")
    endian = "<" if data[:2] == b"II" else ">"
    ifd_off = struct.unpack(endian + "I", data[4:8])[0]
    if ifd_off < 8 or ifd_off + 2 > len(data):
        raise SchemaChangedError("Offset IFD de TIFF fuera de límites.")
    n_entries = struct.unpack(endian + "H", data[ifd_off : ifd_off + 2])[0]
    if not (1 <= n_entries <= 1024) or ifd_off + 2 + n_entries * 12 > len(data):
        raise SchemaChangedError("Directorio IFD de TIFF truncado o inválido.")

    tags: dict[int, tuple[int, int, bytes]] = {}
    for idx in range(n_entries):
        off = ifd_off + 2 + idx * 12
        tag, typ, count, raw_val = struct.unpack(endian + "HHI4s", data[off : off + 12])
        tags[tag] = (typ, count, raw_val)

    if 256 not in tags or 257 not in tags:
        raise SchemaChangedError("TIFF sin etiquetas ImageWidth/ImageLength.")
    width = _read_tiff_uint_array(data, endian, *tags[256])[0]
    height = _read_tiff_uint_array(data, endian, *tags[257])[0]
    if not (1 <= width <= _MAX_IMAGE_DIM and 1 <= height <= _MAX_IMAGE_DIM):
        raise SchemaChangedError(f"Dimensiones TIFF inválidas: {width}x{height}.")

    if 273 in tags and 279 in tags:
        offsets = _read_tiff_uint_array(data, endian, *tags[273])
        counts = _read_tiff_uint_array(data, endian, *tags[279])
    elif 324 in tags and 325 in tags:
        offsets = _read_tiff_uint_array(data, endian, *tags[324])
        counts = _read_tiff_uint_array(data, endian, *tags[325])
    else:
        raise SchemaChangedError("TIFF sin etiquetas de datos de imagen (strips/tiles).")

    if not offsets or len(offsets) != len(counts):
        raise SchemaChangedError("Desajuste entre offsets y tamaños de bloques TIFF.")
    total_payload = 0
    for blk_off, blk_len in zip(offsets, counts, strict=True):
        if blk_off < 8 or blk_len <= 0 or blk_off + blk_len > len(data):
            raise SchemaChangedError("Bloque de datos TIFF truncado o fuera de límites.")
        total_payload += blk_len
    if total_payload <= 0:
        raise SchemaChangedError("TIFF sin datos de imagen.")
    return int(width), int(height)


def read_image_dimensions(data: bytes) -> tuple[int, int] | None:
    """Validate structure and return (width, height) for PNG, JPEG, or TIFF."""
    mime = detect_image_mime(data)
    if mime == "image/png":
        return validate_png_structure(data)
    if mime == "image/jpeg":
        return validate_jpeg_structure(data)
    if mime == "image/tiff":
        return validate_tiff_structure(data)
    return None


def _build_jpeg_huffman(lengths: list[int], symbols: bytes) -> dict[tuple[int, int], int]:
    """Build canonical Huffman lookup table mapping (bit_length, code) -> symbol."""
    table: dict[tuple[int, int], int] = {}
    code = 0
    idx = 0
    for bits in range(1, 17):
        for _ in range(lengths[bits - 1]):
            if idx >= len(symbols):
                return table
            table[(bits, code)] = symbols[idx]
            code += 1
            idx += 1
        code <<= 1
    return table


def _is_blank_jpeg(data: bytes) -> bool:
    """Return True if a baseline SOF0 JPEG has uniform DC and zero AC across all MCUs."""
    pos = 2
    width = 0
    height = 0
    comps: dict[int, tuple[int, int]] = {}
    dc_tables: dict[int, dict[tuple[int, int], int]] = {}
    ac_tables: dict[int, dict[tuple[int, int], int]] = {}
    dri = 0
    scan_comps: list[tuple[int, int, int]] = []
    scan_start = -1
    segments = 0

    while pos + 2 <= len(data) and segments < 4096:
        segments += 1
        if data[pos] != 0xFF:
            return False
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker in (0x00, 0xD8) or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xD9:
            break
        if pos + 2 > len(data):
            return False
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > len(data):
            return False
        seg = data[pos + 2 : pos + seg_len]
        if marker == 0xC0:
            if len(seg) < 6:
                return False
            prec, height, width, nc = struct.unpack(">BHHB", seg[:6])
            if prec != 8 or len(seg) < 6 + nc * 3:
                return False
            for i in range(nc):
                cid, hv, _ = struct.unpack(">BBB", seg[6 + i * 3 : 9 + i * 3])
                h_s, v_s = hv >> 4, hv & 0x0F
                if h_s < 1 or v_s < 1:
                    return False
                comps[cid] = (h_s, v_s)
        elif marker in (0xC1, 0xC2):
            return False
        elif marker == 0xDD and len(seg) >= 2:
            dri = struct.unpack(">H", seg[:2])[0]
        elif marker == 0xC4:
            p = 0
            while p + 17 <= len(seg):
                tcth = seg[p]
                tc, th = tcth >> 4, tcth & 0x0F
                lengths = list(seg[p + 1 : p + 17])
                nsym = sum(lengths)
                if p + 17 + nsym > len(seg):
                    return False
                syms = seg[p + 17 : p + 17 + nsym]
                tbl = _build_jpeg_huffman(lengths, syms)
                if tc == 0:
                    dc_tables[th] = tbl
                else:
                    ac_tables[th] = tbl
                p += 17 + nsym
        elif marker == 0xDA:
            if not seg:
                return False
            ns = seg[0]
            if len(seg) < 1 + ns * 2:
                return False
            for i in range(ns):
                cid = seg[1 + i * 2]
                tdta = seg[2 + i * 2]
                scan_comps.append((cid, tdta >> 4, tdta & 0x0F))
            scan_start = pos + seg_len
            break
        pos += seg_len

    if width * height < 2 or not comps or not scan_comps or scan_start < 0:
        return False

    max_h = max(h for h, _ in comps.values())
    max_v = max(v for _, v in comps.values())
    total_mcus = math.ceil(width / (8 * max_h)) * math.ceil(height / (8 * max_v))

    buf = 0
    nbits = 0
    idx = scan_start
    n = len(data)

    def read_bit() -> int | None:
        nonlocal buf, nbits, idx
        if nbits == 0:
            if idx >= n:
                return None
            b = data[idx]
            idx += 1
            if b == 0xFF:
                if idx < n and data[idx] == 0x00:
                    idx += 1
                else:
                    return None
            buf = b
            nbits = 8
        nbits -= 1
        return (buf >> nbits) & 1

    def decode_sym(tbl: dict[tuple[int, int], int]) -> int | None:
        code = 0
        for length in range(1, 17):
            bit = read_bit()
            if bit is None:
                return None
            code = (code << 1) | bit
            sym = tbl.get((length, code))
            if sym is not None:
                return sym
        return None

    def read_bits(count: int) -> int | None:
        val = 0
        for _ in range(count):
            bit = read_bit()
            if bit is None:
                return None
            val = (val << 1) | bit
        return val

    first_dc: dict[int, int] = {}
    prev_dc: dict[int, int] = {}

    for mcu_i in range(total_mcus):
        if dri > 0 and mcu_i > 0 and mcu_i % dri == 0:
            nbits = 0
            if idx + 1 < n and data[idx] == 0xFF and 0xD0 <= data[idx + 1] <= 0xD7:
                idx += 2
            prev_dc.clear()

        for cid, td, ta in scan_comps:
            comp_samp = comps.get(cid)
            dc_tbl = dc_tables.get(td)
            ac_tbl = ac_tables.get(ta)
            if comp_samp is None or dc_tbl is None or ac_tbl is None:
                return False
            h_s, v_s = comp_samp
            for _ in range(h_s * v_s):
                s = decode_sym(dc_tbl)
                if s is None or s > 11:
                    return False
                if s == 0:
                    diff = 0
                else:
                    raw_val = read_bits(s)
                    if raw_val is None:
                        return False
                    diff = raw_val - ((1 << s) - 1) if raw_val < (1 << (s - 1)) else raw_val
                dc_val = prev_dc.get(cid, 0) + diff
                prev_dc[cid] = dc_val
                if cid not in first_dc:
                    first_dc[cid] = dc_val
                elif dc_val != first_dc[cid]:
                    return False

                ac_sym = decode_sym(ac_tbl)
                if ac_sym != 0x00:
                    return False
    return True


def _reconstruct_png_row(
    filt: int,
    raw_row: bytes,
    prev_row: bytes,
    bpp: int,
) -> bytes | None:
    """Reconstruct a single filtered PNG scanline."""
    if filt == 0:
        return raw_row
    out = bytearray(raw_row)
    length = len(out)
    if filt == 1:
        for i in range(bpp, length):
            out[i] = (out[i] + out[i - bpp]) & 0xFF
    elif filt == 2:
        for i in range(length):
            out[i] = (out[i] + prev_row[i]) & 0xFF
    elif filt == 3:
        for i in range(length):
            a = out[i - bpp] if i >= bpp else 0
            b = prev_row[i]
            out[i] = (out[i] + ((a + b) >> 1)) & 0xFF
    elif filt == 4:
        for i in range(length):
            a = out[i - bpp] if i >= bpp else 0
            b = prev_row[i]
            c = prev_row[i - bpp] if i >= bpp else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
            out[i] = (out[i] + pr) & 0xFF
    else:
        return None
    return bytes(out)


def _is_blank_png(data: bytes) -> bool:
    """Return True if a non-interlaced 8-bit PNG has uniform pixels or all-zero alpha."""
    pos = 8
    width = 0
    height = 0
    bit_depth = 0
    color_type = -1
    interlace = 0
    idat_chunks: list[bytes] = []
    chunks = 0

    while pos + 12 <= len(data) and chunks < 4096:
        chunks += 1
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        if ctype == b"IHDR" and length == 13:
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(
                ">IIBBBBB", payload
            )
        elif ctype == b"IDAT":
            idat_chunks.append(payload)
        elif ctype == b"IEND":
            break
        pos += 12 + length

    bpp_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if interlace != 0 or bit_depth != 8 or color_type not in bpp_map or not idat_chunks:
        return False

    bpp = bpp_map[color_type]
    has_alpha = color_type in (4, 6)
    if width * height < 2 and not has_alpha:
        return False

    row_bytes = width * bpp
    stride = 1 + row_bytes
    decompressor = zlib.decompressobj()
    chunk_idx = 0
    pending = bytearray()
    prev_row = b"\x00" * row_bytes
    uniform_row: bytes | None = None
    all_uniform = True
    all_transparent = has_alpha
    zero_tail = b"\x00" * (row_bytes - bpp)
    zero_row = b"\x00" * row_bytes

    for y in range(height):
        while len(pending) < stride:
            if decompressor.unconsumed_tail:
                piece = decompressor.decompress(
                    decompressor.unconsumed_tail, stride - len(pending)
                )
            elif chunk_idx < len(idat_chunks):
                piece = decompressor.decompress(idat_chunks[chunk_idx], stride - len(pending))
                chunk_idx += 1
            else:
                piece = decompressor.flush(stride - len(pending))
                if not piece:
                    return False
            pending.extend(piece)

        filt = pending[0]
        raw_row = bytes(pending[1:stride])
        del pending[:stride]

        # Fast-paths only when every previous pixel is identical (all_uniform=True).
        # If all_transparent is also True, uniform_row already has alpha==0 everywhere.
        if all_uniform and uniform_row is not None:
            if filt == 0 and raw_row == uniform_row:
                prev_row = uniform_row
                continue
            if filt == 1 and raw_row[:bpp] == uniform_row[:bpp] and raw_row[bpp:] == zero_tail:
                prev_row = uniform_row
                continue
            if filt == 2 and y > 0 and raw_row == zero_row:
                prev_row = uniform_row
                continue

        recon = _reconstruct_png_row(filt, raw_row, prev_row, bpp)
        if recon is None:
            return False

        if y == 0:
            uniform_row = recon[:bpp] * width

        if all_uniform and recon != uniform_row:
            all_uniform = False

        if all_transparent and any(recon[i] != 0 for i in range(bpp - 1, row_bytes, bpp)):
            all_transparent = False

        if not all_uniform and not all_transparent:
            return False

        prev_row = recon

    if all_transparent:
        return True
    return all_uniform and width * height >= 2


def is_blank_image(data: bytes, mime: str) -> bool:
    """Detect uniform/blank WMS tiles by inspecting decoded PNG pixels or JPEG MCUs."""
    if mime == "image/jpeg":
        return _is_blank_jpeg(data)
    if mime == "image/png":
        return _is_blank_png(data)
    return False
