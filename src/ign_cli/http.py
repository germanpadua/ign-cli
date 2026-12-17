# SPDX-License-Identifier: MIT
"""HTTP client with polite retries, structural validation, redirects, and cache."""

from __future__ import annotations

import json
import math
import struct
import time
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.errors import (
    BlockedError,
    IgnCliError,
    NetworkError,
    NoDataError,
    RateLimitedError,
    RequestTimeoutError,
    SchemaChangedError,
    UpstreamError,
)

_RETRYABLE_STATUSES = frozenset({429, 502, 503, 504})
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_RETRY_BACKOFF_S = (1.0, 2.0, 4.0)
_MAX_RETRY_AFTER_S = 10.0
_MAX_REDIRECTS = 5
_MAX_IMAGE_DIM = 65535
_OFFICIAL_HOST_SUFFIXES = (".ign.es", ".idee.es", ".cnig.es")

_JPEG_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)


def _format_ts(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class HttpResponse:
    """Normalized HTTP response wrapper."""

    status_code: int
    content: bytes
    headers: dict[str, str]
    url: str
    method: str
    elapsed_ms: int
    cached: bool = False
    retrieved_at: str = ""
    cache_key: str | None = None

    @property
    def content_type(self) -> str:
        """Return lower-cased Content-Type header without parameters."""
        for key, value in self.headers.items():
            if key.lower() == "content-type":
                return value.split(";", 1)[0].strip().lower()
        return ""

    def provenance_dict(self) -> dict[str, Any]:
        """Return request metadata for --provenance."""
        return {
            "method": self.method,
            "url": self.url,
            "http_status": self.status_code,
            "bytes": len(self.content),
            "cached": self.cached,
            "retrieved_at": self.retrieved_at,
            "elapsed_ms": self.elapsed_ms,
        }


def extract_xml_exception(body: bytes) -> str | None:
    """Extract OGC ServiceException or ExceptionText from an XML error body."""
    stripped = body.lstrip()
    if not stripped.startswith(b"<"):
        return None
    try:
        root = ET.fromstring(stripped)
    except ET.ParseError:
        return None

    for elem in root.iter():
        local = elem.tag.rsplit("}", 1)[-1]
        if local in ("ServiceException", "ExceptionText") and elem.text:
            text = " ".join(elem.text.split())
            if text:
                return text
    return None


def validate_json_response(resp: HttpResponse) -> Any:
    """Parse JSON and reject HTML/XML or HTTP 200 OGC logical errors."""
    ctype = resp.content_type
    if "xml" in ctype or "html" in ctype or resp.content.lstrip().startswith(b"<"):
        xml_msg = extract_xml_exception(resp.content)
        if xml_msg:
            raise UpstreamError(
                "El servicio devolvió un error XML en lugar de JSON.",
                detail=xml_msg,
                upstream={"http_status": resp.status_code, "url": resp.url},
            )
        raise SchemaChangedError(
            "Respuesta inesperada (XML/HTML) cuando se esperaba JSON.",
            detail=f"Content-Type: {ctype or 'desconocido'}",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )

    try:
        parsed = json.loads(resp.content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SchemaChangedError(
            "No se pudo decodificar la respuesta JSON del servicio.",
            detail=str(exc),
            upstream={"http_status": resp.status_code, "url": resp.url},
        ) from exc

    if isinstance(parsed, dict) and "code" in parsed and "description" in parsed:
        code = str(parsed["code"])
        desc = str(parsed["description"])
        raise UpstreamError(
            "El servicio rechazó la petición.",
            detail=f"{code}: {desc}",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )
    return parsed


def _detect_image_mime(data: bytes) -> str | None:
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
    mime = _detect_image_mime(data)
    if mime == "image/png":
        return validate_png_structure(data)
    if mime == "image/jpeg":
        return validate_jpeg_structure(data)
    if mime == "image/tiff":
        return validate_tiff_structure(data)
    return None


def validate_image_response(
    resp: HttpResponse,
    *,
    min_bytes: int = 100,
    expected_mime: str | None = None,
) -> tuple[str, tuple[int, int]]:
    """Validate Content-Type, structure, expected MIME, and empty-tile threshold."""
    ctype = resp.content_type
    if "xml" in ctype or "html" in ctype or resp.content.lstrip().startswith(b"<"):
        xml_msg = extract_xml_exception(resp.content)
        raise UpstreamError(
            "El servicio devolvió un error en lugar de una imagen.",
            detail=xml_msg or f"Content-Type: {ctype or 'text/xml'}",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )

    if ctype and not ctype.startswith("image/"):
        raise SchemaChangedError(
            "El servicio no devolvió un Content-Type de imagen.",
            detail=f"Content-Type: {ctype}",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )

    mime = _detect_image_mime(resp.content)
    if mime is None:
        raise SchemaChangedError(
            "El cuerpo de la respuesta no corresponde a una imagen PNG, JPEG o TIFF válida.",
            detail=f"Content-Type: {ctype or 'desconocido'}, bytes: {len(resp.content)}",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )

    if expected_mime is not None and mime != expected_mime:
        raise SchemaChangedError(
            f"Formato de imagen inesperado: se esperaba {expected_mime} y llegó {mime}.",
            detail=f"Content-Type: {ctype or 'desconocido'}, bytes: {len(resp.content)}",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )

    if mime == "image/png":
        dims = validate_png_structure(resp.content)
    elif mime == "image/jpeg":
        dims = validate_jpeg_structure(resp.content)
    else:
        dims = validate_tiff_structure(resp.content)

    if len(resp.content) < min_bytes:
        raise NoDataError(
            "La imagen devuelta no contiene cobertura útil (tesela vacía).",
            detail=f"{len(resp.content)} bytes (< {min_bytes} B)",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )
    return mime, dims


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

        # Fast-paths for uniform rows without Python byte loops
        if uniform_row is not None:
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

        if all_transparent and any(recon[i] != 0 for i in range(bpp - 1, row_bytes, bpp)):
            all_transparent = False

        if uniform_row is None:
            first_px = recon[:bpp]
            candidate = first_px * width
            if recon == candidate:
                uniform_row = candidate
            elif not all_transparent:
                return False
        elif recon != uniform_row and not all_transparent:
            return False

        prev_row = recon

    if all_transparent:
        return True
    return uniform_row is not None and width * height >= 2


def is_blank_image(data: bytes, mime: str) -> bool:
    """Detect uniform/blank WMS tiles by inspecting decoded PNG pixels or JPEG MCUs."""
    if mime == "image/jpeg":
        return _is_blank_jpeg(data)
    if mime == "image/png":
        return _is_blank_png(data)
    return False


def validate_xml_response(resp: HttpResponse) -> ET.Element:
    """Parse XML and reject HTML or OGC ServiceExceptionReport/ExceptionReport."""
    try:
        root = ET.fromstring(resp.content)
    except ET.ParseError as exc:
        raise SchemaChangedError(
            "No se pudo parsear la respuesta XML del servicio.",
            detail=str(exc),
            upstream={"http_status": resp.status_code, "url": resp.url},
        ) from exc

    local_root = root.tag.rsplit("}", 1)[-1]
    if local_root.lower() == "html":
        raise SchemaChangedError(
            "El servicio devolvió HTML en lugar de XML.",
            detail=f"Content-Type: {resp.content_type or 'desconocido'}",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )
    if local_root in ("ServiceExceptionReport", "ExceptionReport"):
        xml_msg = extract_xml_exception(resp.content)
        raise UpstreamError(
            "El servicio devolvió un informe de excepción XML.",
            detail=xml_msg or local_root,
            upstream={"http_status": resp.status_code, "url": resp.url},
        )
    return root


def _parse_retry_after(headers: httpx.Headers) -> float | None:
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    try:
        seconds = float(raw.strip())
    except ValueError:
        return None
    if seconds <= 0:
        return None
    return min(seconds, _MAX_RETRY_AFTER_S)


def _is_allowed_redirect_target(target_url: str, initial_host: str) -> bool:
    parsed = urlparse(target_url)
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if host == initial_host.lower():
        return True
    return any(host == suf.lstrip(".") or host.endswith(suf) for suf in _OFFICIAL_HOST_SUFFIXES)


class HttpClient:
    """Polite synchronous HTTP client with retries, caching, and bounded redirects."""

    def __init__(
        self,
        config: Config,
        *,
        cache: DiskCache | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.config = config
        self.cache = cache
        self._sleep = sleep_fn
        self._clock = clock if clock is not None else time.time
        self.diagnostics: list[dict[str, Any]] = []
        timeout = httpx.Timeout(
            config.timeout_s,
            connect=min(config.timeout_s, config.connect_timeout_s),
        )
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": config.user_agent},
            transport=transport,
        )

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx client."""
        self._client.close()

    def invalidate_cache(self, resp: HttpResponse) -> None:
        """Evict a cached response when downstream adapter validation rejects its schema."""
        if self.cache is not None and resp.cache_key is not None:
            self.cache.delete(resp.cache_key)

    def _record_diag(self, resp: HttpResponse) -> None:
        if self.config.verbose and not self.config.quiet:
            parsed = urlparse(resp.url)
            self.diagnostics.append(
                {
                    "method": resp.method,
                    "host": parsed.hostname or "",
                    "path": parsed.path,
                    "http_status": resp.status_code,
                    "elapsed_ms": resp.elapsed_ms,
                    "cached": resp.cached,
                }
            )

    def _backoff_for_attempt(self, attempt: int, headers: httpx.Headers | None = None) -> float:
        if headers is not None:
            retry_after = _parse_retry_after(headers)
            if retry_after is not None:
                return retry_after
        idx = min(attempt, len(_RETRY_BACKOFF_S) - 1)
        return _RETRY_BACKOFF_S[idx]

    def _map_http_error(
        self, resp: HttpResponse
    ) -> UpstreamError | BlockedError | RateLimitedError:
        detail = extract_xml_exception(resp.content) or resp.content[:240].decode(
            "utf-8", errors="replace"
        ).strip()
        upstream = {"http_status": resp.status_code, "url": resp.url}
        if resp.status_code == 403:
            return BlockedError(
                "Acceso bloqueado por el servicio (HTTP 403).",
                detail=detail or None,
                upstream=upstream,
            )
        if resp.status_code == 429:
            return RateLimitedError(
                "Límite de peticiones alcanzado en el servicio (HTTP 429).",
                detail=detail or None,
                upstream=upstream,
            )
        return UpstreamError(
            f"El servicio respondió con HTTP {resp.status_code}.",
            detail=detail or None,
            upstream=upstream,
        )

    def _execute_with_redirects(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None,
        json_body: Any,
        headers: dict[str, str],
        byte_limit: int,
    ) -> HttpResponse:
        initial_host = (urlparse(url).hostname or "").lower()
        curr_method = method.upper()
        curr_url = url
        curr_params = params
        curr_json = json_body
        seen_urls: set[str] = {curr_url}
        t0 = time.monotonic()

        for redirect_idx in range(_MAX_REDIRECTS + 1):
            with self._client.stream(
                curr_method,
                curr_url,
                params=curr_params,
                json=curr_json,
                headers=headers,
            ) as raw_resp:
                if raw_resp.status_code in _REDIRECT_STATUSES:
                    location = raw_resp.headers.get("Location")
                    if not location or redirect_idx >= _MAX_REDIRECTS:
                        raise UpstreamError(
                            "Demasiadas redirecciones o cabecera Location ausente.",
                            upstream={
                                "http_status": raw_resp.status_code,
                                "url": str(raw_resp.url),
                            },
                        )
                    next_url = urljoin(str(raw_resp.url), location)
                    if not _is_allowed_redirect_target(next_url, initial_host):
                        parsed_next = urlparse(next_url)
                        raise UpstreamError(
                            "Redirección bloqueada hacia un origen o protocolo no autorizado.",
                            detail=f"Destino: {parsed_next.scheme}://{parsed_next.netloc}",
                            upstream={
                                "http_status": raw_resp.status_code,
                                "url": str(raw_resp.url),
                            },
                        )
                    if next_url in seen_urls:
                        raise UpstreamError(
                            "Bucle de redirecciones detectado.",
                            upstream={
                                "http_status": raw_resp.status_code,
                                "url": str(raw_resp.url),
                            },
                        )
                    seen_urls.add(next_url)
                    if raw_resp.status_code in (301, 302, 303) and curr_method != "GET":
                        curr_method = "GET"
                        curr_json = None
                    curr_url = next_url
                    curr_params = None
                    continue

                chunks: list[bytes] = []
                total = 0
                for chunk in raw_resp.iter_bytes():
                    total += len(chunk)
                    if total > byte_limit:
                        raise UpstreamError(
                            f"La respuesta supera el límite permitido ({byte_limit} bytes).",
                            detail=f"Leídos >{byte_limit} bytes desde {raw_resp.url}",
                            hint="Reduce el tamaño o bbox de la consulta.",
                            upstream={
                                "http_status": raw_resp.status_code,
                                "url": str(raw_resp.url),
                            },
                        )
                    chunks.append(chunk)

                elapsed_ms = round((time.monotonic() - t0) * 1000)
                return HttpResponse(
                    status_code=raw_resp.status_code,
                    content=b"".join(chunks),
                    headers=dict(raw_resp.headers),
                    url=str(raw_resp.url),
                    method=curr_method,
                    elapsed_ms=elapsed_ms,
                    cached=False,
                    retrieved_at=_format_ts(self._clock()),
                )

        raise UpstreamError("Límite de redirecciones excedido.", upstream={"url": url})

    def request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Any = None,
        headers: Mapping[str, str] | None = None,
        accept: str | None = None,
        cache_ttl_s: int = 0,
        max_bytes: int | None = None,
        validator: Callable[[HttpResponse], Any] | None = None,
    ) -> HttpResponse:
        """Execute a request with cache lookup, bounded streaming, retries, and validation."""
        cache_key: str | None = None
        if cache_ttl_s > 0 and self.cache is not None:
            cache_key = self.cache.make_key(method, url, params=params, json_body=json_body)
            entry = self.cache.get(cache_key)
            if entry is not None:
                cached_resp = HttpResponse(
                    status_code=200,
                    content=entry.data,
                    headers={"Content-Type": entry.content_type} if entry.content_type else {},
                    url=url,
                    method=method.upper(),
                    elapsed_ms=0,
                    cached=True,
                    retrieved_at=_format_ts(entry.created_at),
                    cache_key=cache_key,
                )
                try:
                    if validator is not None:
                        validator(cached_resp)
                except IgnCliError:
                    self.cache.delete(cache_key)
                else:
                    self._record_diag(cached_resp)
                    return cached_resp

        req_headers = dict(headers or {})
        if accept is not None and "Accept" not in req_headers:
            req_headers["Accept"] = accept
        byte_limit = max_bytes if max_bytes is not None else self.config.max_json_bytes

        last_exc: Exception | None = None
        last_resp: HttpResponse | None = None

        for attempt in range(self.config.retries + 1):
            try:
                resp = self._execute_with_redirects(
                    method,
                    url,
                    params=params,
                    json_body=json_body,
                    headers=req_headers,
                    byte_limit=byte_limit,
                )

                if resp.status_code in _RETRYABLE_STATUSES and attempt < self.config.retries:
                    last_resp = resp
                    raw_headers = httpx.Headers(resp.headers)
                    self._sleep(self._backoff_for_attempt(attempt, raw_headers))
                    continue

                if not (200 <= resp.status_code < 300):
                    raise self._map_http_error(resp)

                if validator is not None:
                    validator(resp)

                if cache_key is not None and self.cache is not None:
                    self.cache.set(
                        cache_key,
                        resp.content,
                        cache_ttl_s,
                        content_type=resp.content_type,
                    )
                    resp = HttpResponse(
                        status_code=resp.status_code,
                        content=resp.content,
                        headers=resp.headers,
                        url=resp.url,
                        method=resp.method,
                        elapsed_ms=resp.elapsed_ms,
                        cached=False,
                        retrieved_at=resp.retrieved_at,
                        cache_key=cache_key,
                    )

                self._record_diag(resp)
                return resp

            except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                last_exc = exc
                if attempt < self.config.retries:
                    self._sleep(self._backoff_for_attempt(attempt))
                    continue
                if isinstance(exc, httpx.TimeoutException):
                    raise RequestTimeoutError(
                        "Tiempo de espera agotado al conectar con el servicio.",
                        detail=str(exc),
                        upstream={"url": url},
                    ) from exc
                raise NetworkError(
                    "Error de red al comunicar con el servicio.",
                    detail=str(exc),
                    upstream={"url": url},
                ) from exc
            except httpx.HTTPError as exc:
                raise NetworkError(
                    "Error HTTP inesperado al comunicar con el servicio.",
                    detail=str(exc),
                    upstream={"url": url},
                ) from exc

        if last_resp is not None:
            raise self._map_http_error(last_resp)
        raise NetworkError(
            "Error de red tras agotar los reintentos.",
            detail=str(last_exc) if last_exc else None,
            upstream={"url": url},
        )

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        cache_ttl_s: int = 0,
        max_bytes: int | None = None,
    ) -> tuple[Any, HttpResponse]:
        """GET JSON with semantic validation."""
        holder: list[Any] = []

        def _val(r: HttpResponse) -> None:
            holder.clear()
            holder.append(validate_json_response(r))

        resp = self.request(
            "GET",
            url,
            params=params,
            accept="application/json",
            cache_ttl_s=cache_ttl_s,
            max_bytes=max_bytes,
            validator=_val,
        )
        return holder[0], resp

    def post_json(
        self,
        url: str,
        *,
        json_body: Any,
        cache_ttl_s: int = 0,
        max_bytes: int | None = None,
    ) -> tuple[Any, HttpResponse]:
        """POST JSON with semantic validation."""
        holder: list[Any] = []

        def _val(r: HttpResponse) -> None:
            holder.clear()
            holder.append(validate_json_response(r))

        resp = self.request(
            "POST",
            url,
            json_body=json_body,
            accept="application/json",
            cache_ttl_s=cache_ttl_s,
            max_bytes=max_bytes,
            validator=_val,
        )
        return holder[0], resp

    def get_xml(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        cache_ttl_s: int = 0,
        max_bytes: int | None = None,
    ) -> tuple[ET.Element, HttpResponse]:
        """GET XML with semantic validation."""
        holder: list[ET.Element] = []

        def _val(r: HttpResponse) -> None:
            holder.clear()
            holder.append(validate_xml_response(r))

        resp = self.request(
            "GET",
            url,
            params=params,
            accept="application/xml, text/xml",
            cache_ttl_s=cache_ttl_s,
            max_bytes=max_bytes,
            validator=_val,
        )
        return holder[0], resp

    def get_image(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        min_bytes: int = 100,
        expected_mime: str | None = None,
        cache_ttl_s: int = 0,
        max_bytes: int | None = None,
    ) -> tuple[str, HttpResponse]:
        """GET binary image with Content-Type, structural, and empty-tile validation."""
        holder: list[str] = []

        def _val(r: HttpResponse) -> None:
            holder.clear()
            mime, _dims = validate_image_response(
                r, min_bytes=min_bytes, expected_mime=expected_mime
            )
            holder.append(mime)

        resp = self.request(
            "GET",
            url,
            params=params,
            accept="image/*",
            cache_ttl_s=cache_ttl_s,
            max_bytes=max_bytes if max_bytes is not None else self.config.max_binary_bytes,
            validator=_val,
        )
        return holder[0], resp
