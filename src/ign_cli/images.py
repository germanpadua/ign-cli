# SPDX-License-Identifier: MIT
"""Pure-stdlib structural image validation (PNG/JPEG/TIFF) and blank-tile detection."""

from __future__ import annotations

import math
import struct
import zlib

from ign_cli.errors import SchemaChangedError

_MAX_IMAGE_DIM = 65535
_MAX_PNG_DECOMPRESSED_BYTES = 160 * 1024 * 1024
_PNG_COLOR_DEPTHS: dict[int, frozenset[int]] = {
    0: frozenset({1, 2, 4, 8, 16}),
    2: frozenset({8, 16}),
    3: frozenset({1, 2, 4, 8}),
    4: frozenset({8, 16}),
    6: frozenset({8, 16}),
}
_PNG_CHANNELS: dict[int, int] = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
_ADAM7_PASSES: tuple[tuple[int, int, int, int], ...] = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)
_JPEG_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)
_JPEG_POST_SCAN_MARKERS = frozenset({0xC4, 0xDA, 0xDB, 0xDD, 0xFE} | set(range(0xE0, 0xF0)))


def detect_image_mime(data: bytes) -> str | None:
    """Detect PNG, JPEG, or TIFF MIME type from magic bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    return None


def _png_passes(
    width: int, height: int, bit_depth: int, color_type: int, interlace: int
) -> list[tuple[int, int]]:
    channels = _PNG_CHANNELS[color_type]
    if interlace == 0:
        row_bytes = (width * channels * bit_depth + 7) // 8
        return [(height, 1 + row_bytes)]
    passes: list[tuple[int, int]] = []
    for x0, y0, dx, dy in _ADAM7_PASSES:
        pw = (width - x0 + dx - 1) // dx if width > x0 else 0
        ph = (height - y0 + dy - 1) // dy if height > y0 else 0
        if pw > 0 and ph > 0:
            row_bytes = (pw * channels * bit_depth + 7) // 8
            passes.append((ph, 1 + row_bytes))
    return passes


def _validate_png_idat_stream(
    idat_chunks: list[bytes],
    passes: list[tuple[int, int]],
) -> None:
    expected_size = sum(ph * stride for ph, stride in passes)
    if expected_size <= 0 or expected_size > _MAX_PNG_DECOMPRESSED_BYTES:
        raise SchemaChangedError(
            f"Tamaño descomprimido PNG fuera de límites: {expected_size} bytes."
        )

    decompressor = zlib.decompressobj()
    total_out = 0
    pass_idx = 0
    row_in_pass = 0
    byte_in_row = 0

    def _consume(piece: bytes) -> None:
        nonlocal total_out, pass_idx, row_in_pass, byte_in_row
        if not piece:
            return
        total_out += len(piece)
        if total_out > expected_size:
            raise SchemaChangedError("El flujo IDAT PNG excede el tamaño de imagen esperado.")
        offset = 0
        plen = len(piece)
        while offset < plen:
            pass_height, stride = passes[pass_idx]
            if byte_in_row == 0 and piece[offset] > 4:
                raise SchemaChangedError(f"Filtro de scanline PNG inválido: {piece[offset]}.")
            rem_in_row = stride - byte_in_row
            avail = plen - offset
            if avail < rem_in_row:
                byte_in_row += avail
                offset = plen
            else:
                offset += rem_in_row
                byte_in_row = 0
                row_in_pass += 1
                if row_in_pass == pass_height:
                    pass_idx += 1
                    row_in_pass = 0

    try:
        for chunk in idat_chunks:
            if decompressor.eof:
                raise SchemaChangedError(
                    "Datos adicionales tras el fin del flujo comprimido IDAT de PNG."
                )
            _consume(decompressor.decompress(chunk, 65536))
            while decompressor.unconsumed_tail and not decompressor.eof:
                prev_tail = decompressor.unconsumed_tail
                piece = decompressor.decompress(prev_tail, 65536)
                _consume(piece)
                if not piece and len(decompressor.unconsumed_tail) >= len(prev_tail):
                    raise SchemaChangedError("Flujo comprimido IDAT de PNG sin progreso.")
        if decompressor.unused_data:
            raise SchemaChangedError(
                "Datos adicionales tras el fin del flujo comprimido IDAT de PNG."
            )
        while not decompressor.eof:
            tail = decompressor.flush(65536)
            if not tail:
                break
            _consume(tail)
    except zlib.error as exc:
        raise SchemaChangedError(
            "Flujo comprimido IDAT de PNG corrupto.",
            detail=str(exc),
        ) from exc

    if not decompressor.eof:
        raise SchemaChangedError("Flujo comprimido IDAT de PNG truncado.")
    if total_out != expected_size:
        raise SchemaChangedError(
            f"Datos PNG descomprimidos incompletos ({total_out} != {expected_size} bytes)."
        )


def validate_png_structure(data: bytes) -> tuple[int, int]:
    """Validate PNG signature, CRC chunks, IHDR, PLTE, IDAT zlib stream, and IEND."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33:
        raise SchemaChangedError("PNG truncado o con firma inválida.")
    pos = 8
    width = 0
    height = 0
    bit_depth = 0
    color_type = -1
    interlace = -1
    has_ihdr = False
    has_plte = False
    idat_started = False
    idat_finished = False
    has_iend = False
    idat_chunks: list[bytes] = []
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
            width, height, bit_depth, color_type, compression, filter_method, interlace = (
                struct.unpack(">IIBBBBB", payload)
            )
            if not (1 <= width <= _MAX_IMAGE_DIM and 1 <= height <= _MAX_IMAGE_DIM):
                raise SchemaChangedError(f"Dimensiones PNG inválidas: {width}x{height}.")
            allowed_depths = _PNG_COLOR_DEPTHS.get(color_type)
            if allowed_depths is None or bit_depth not in allowed_depths:
                raise SchemaChangedError(
                    f"Combinación color/profundidad PNG inválida: {color_type}/{bit_depth}."
                )
            if compression != 0 or filter_method != 0 or interlace not in (0, 1):
                raise SchemaChangedError("Cabecera IHDR PNG con parámetros no soportados.")
            has_ihdr = True
        elif ctype == b"PLTE":
            if length == 0 or length > 768 or length % 3 != 0:
                raise SchemaChangedError("Chunk PLTE PNG inválido.")
            if idat_started:
                idat_finished = True
            has_plte = True
        elif ctype == b"IDAT":
            if idat_finished:
                raise SchemaChangedError("Chunks IDAT no contiguos en PNG.")
            idat_started = True
            if length > 0:
                idat_chunks.append(payload)
        elif ctype == b"IEND":
            if length != 0:
                raise SchemaChangedError("Chunk IEND PNG con longitud no nula.")
            has_iend = True
            pos = data_end + 4
            break
        elif idat_started:
            idat_finished = True

        pos = data_end + 4

    if not (has_ihdr and idat_chunks and has_iend):
        raise SchemaChangedError("Estructura PNG incompleta (falta IHDR, IDAT o IEND).")
    if color_type == 3 and not has_plte:
        raise SchemaChangedError("PNG indexado sin chunk PLTE.")

    passes = _png_passes(width, height, bit_depth, color_type, interlace)
    _validate_png_idat_stream(idat_chunks, passes)
    return int(width), int(height)


_FastHuffman = tuple[list[tuple[int, int] | None], dict[tuple[int, int], int]]


def _build_jpeg_fast_huffman(lengths: list[int], symbols: bytes) -> _FastHuffman:
    """Build 8-bit fast LUT + 9..16-bit fallback dict for canonical JPEG Huffman."""
    total_syms = sum(lengths)
    if total_syms > 256 or len(symbols) != total_syms:
        raise SchemaChangedError("Tabla Huffman JPEG inconsistente.")
    fast: list[tuple[int, int] | None] = [None] * 256
    slow: dict[tuple[int, int], int] = {}
    code = 0
    idx = 0
    for bits in range(1, 17):
        for _ in range(lengths[bits - 1]):
            if code >= (1 << bits) - 1:
                raise SchemaChangedError(
                    "Tabla Huffman JPEG inválida (código reservado o desbordamiento)."
                )
            sym = symbols[idx]
            idx += 1
            if bits <= 8:
                shift = 8 - bits
                base = code << shift
                entry = (sym, bits)
                for fill in range(1 << shift):
                    fast[base | fill] = entry
            else:
                slow[(bits, code)] = sym
            code += 1
        code <<= 1
    return fast, slow


def _decode_jpeg_baseline_scan(
    data: bytes,
    scan_segments: list[tuple[int, int]],
    width: int,
    height: int,
    comps: dict[int, tuple[int, int]],
    dc_luts: dict[int, _FastHuffman],
    ac_luts: dict[int, _FastHuffman],
    scan_comps: list[tuple[int, int, int]],
    dri: int,
    *,
    check_blank: bool = False,
) -> bool:
    if not scan_segments:
        raise SchemaChangedError("JPEG sin segmentos de datos tras SOS.")
    max_h = max(h for h, _ in comps.values())
    max_v = max(v for _, v in comps.values())

    blocks: list[tuple[int, _FastHuffman, _FastHuffman]] = []
    if len(scan_comps) == 1:
        cid, td, ta = scan_comps[0]
        comp_samp = comps.get(cid)
        dc_lut = dc_luts.get(td)
        ac_lut = ac_luts.get(ta)
        if comp_samp is None or dc_lut is None or ac_lut is None:
            raise SchemaChangedError("Tablas Huffman JPEG incompletas para SOS.")
        h_s, v_s = comp_samp
        comp_w = math.ceil(width * h_s / max_h)
        comp_h = math.ceil(height * v_s / max_v)
        total_mcus = math.ceil(comp_w / 8) * math.ceil(comp_h / 8)
        blocks.append((cid, dc_lut, ac_lut))
    else:
        total_mcus = math.ceil(width / (8 * max_h)) * math.ceil(height / (8 * max_v))
        for cid, td, ta in scan_comps:
            comp_samp = comps.get(cid)
            dc_lut = dc_luts.get(td)
            ac_lut = ac_luts.get(ta)
            if comp_samp is None or dc_lut is None or ac_lut is None:
                raise SchemaChangedError("Tablas Huffman JPEG incompletas para SOS.")
            h_s, v_s = comp_samp
            for _ in range(h_s * v_s):
                blocks.append((cid, dc_lut, ac_lut))

    expected_segments = 1 if dri == 0 else math.ceil(total_mcus / dri)
    if len(scan_segments) != expected_segments:
        raise SchemaChangedError(
            "Número de marcadores de reinicio RST incompatible con el escaneo JPEG."
        )

    seg_idx = 0
    s_start, s_end = scan_segments[0]
    raw = data[s_start:s_end].replace(b"\xff\x00", b"\xff")
    raw_len = len(raw)
    buf = 0
    nbits = 0
    idx = 0

    def _decode_lut(lut: _FastHuffman) -> int | None:
        nonlocal buf, nbits, idx
        fast, slow = lut
        while nbits < 16 and idx < raw_len:
            buf = ((buf << 8) | raw[idx]) & 0xFFFFFFFF
            idx += 1
            nbits += 8
        if nbits >= 8:
            entry = fast[(buf >> (nbits - 8)) & 0xFF]
            if entry is not None:
                sym, bl = entry
                nbits -= bl
                return sym
            code = (buf >> (nbits - 8)) & 0xFF
            for bl in range(9, min(17, nbits + 1)):
                code = (code << 1) | ((buf >> (nbits - bl)) & 1)
                sym_slow = slow.get((bl, code))
                if sym_slow is not None:
                    nbits -= bl
                    return sym_slow
            return None
        code = 0
        for bl in range(1, nbits + 1):
            code = (code << 1) | ((buf >> (nbits - bl)) & 1)
            entry = fast[code << (8 - bl)]
            if entry is not None and entry[1] == bl:
                nbits -= bl
                return entry[0]
        return None

    is_uniform = True
    first_dc: dict[int, int] = {}
    prev_dc: dict[int, int] = {}

    for mcu_i in range(total_mcus):
        if dri > 0 and mcu_i > 0 and mcu_i % dri == 0:
            seg_idx += 1
            if seg_idx >= len(scan_segments):
                raise SchemaChangedError("Faltan marcadores de reinicio RST en JPEG.")
            s_start, s_end = scan_segments[seg_idx]
            raw = data[s_start:s_end].replace(b"\xff\x00", b"\xff")
            raw_len = len(raw)
            buf = 0
            nbits = 0
            idx = 0
            if check_blank:
                prev_dc.clear()

        for cid, dc_lut, ac_lut in blocks:
            s = _decode_lut(dc_lut)
            if s is None or s > 11:
                raise SchemaChangedError("Datos DC Huffman JPEG inválidos o truncados.")
            if s > 0:
                while nbits < s and idx < raw_len:
                    buf = ((buf << 8) | raw[idx]) & 0xFFFFFFFF
                    idx += 1
                    nbits += 8
                if nbits < s:
                    raise SchemaChangedError("Datos DC JPEG truncados.")
                raw_val = (buf >> (nbits - s)) & ((1 << s) - 1)
                nbits -= s
                if check_blank and is_uniform:
                    diff = raw_val - ((1 << s) - 1) if raw_val < (1 << (s - 1)) else raw_val
                    dc_val = prev_dc.get(cid, 0) + diff
                    prev_dc[cid] = dc_val
                    if cid not in first_dc:
                        first_dc[cid] = dc_val
                    elif dc_val != first_dc[cid]:
                        is_uniform = False
            elif check_blank and is_uniform:
                dc_val = prev_dc.get(cid, 0)
                prev_dc[cid] = dc_val
                if cid not in first_dc:
                    first_dc[cid] = dc_val
                elif dc_val != first_dc[cid]:
                    is_uniform = False

            ac_idx = 1
            while ac_idx < 64:
                ac_sym = _decode_lut(ac_lut)
                if ac_sym is None:
                    raise SchemaChangedError("Datos AC Huffman JPEG inválidos o truncados.")
                if ac_sym == 0x00:
                    break
                if check_blank:
                    is_uniform = False
                run = ac_sym >> 4
                size = ac_sym & 0x0F
                if size == 0 and run != 15:
                    raise SchemaChangedError("Símbolo AC Huffman JPEG inválido.")
                ac_idx += run + 1
                if ac_idx > 64:
                    raise SchemaChangedError("Bloque AC JPEG excede 64 coeficientes.")
                if size > 0:
                    while nbits < size and idx < raw_len:
                        buf = ((buf << 8) | raw[idx]) & 0xFFFFFFFF
                        idx += 1
                        nbits += 8
                    if nbits < size:
                        raise SchemaChangedError("Datos AC JPEG truncados.")
                    nbits -= size
    return is_uniform


def _inspect_jpeg(data: bytes, *, check_blank: bool = False) -> tuple[int, int, bool | None]:
    """Validate JPEG structure and optionally check uniform/blank baseline MCUs."""
    if len(data) < 16 or data[:2] != b"\xff\xd8":
        raise SchemaChangedError("JPEG truncado o sin marcador SOI.")
    pos = 2
    width = 0
    height = 0
    sof_marker = 0
    sof_prec = 0
    has_sof = False
    has_sos = False
    has_eoi = False
    comps: dict[int, tuple[int, int]] = {}
    comp_dqt: dict[int, int] = {}
    dqt_tables: set[int] = set()
    dc_luts: dict[int, _FastHuffman] = {}
    ac_luts: dict[int, _FastHuffman] = {}
    seen_scan_comps: set[int] = set()
    all_uniform = True
    dri = 0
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
        if 0xD0 <= marker <= 0xD7:
            raise SchemaChangedError("Marcador de reinicio RST fuera de un escaneo JPEG.")
        if marker == 0x00 or marker == 0xD8:
            continue
        if marker == 0xD9:
            has_eoi = True
            break
        if pos + 2 > len(data):
            raise SchemaChangedError("Segmento JPEG truncado.")
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > len(data):
            raise SchemaChangedError("Longitud de segmento JPEG fuera de límites.")
        seg = data[pos + 2 : pos + seg_len]

        if marker in _JPEG_SOF_MARKERS:
            if seg_len < 8:
                raise SchemaChangedError("Segmento SOF JPEG truncado.")
            prec, height, width, nc = struct.unpack(">BHHB", seg[:6])
            if prec not in (8, 12) or not (1 <= nc <= 4) or seg_len != 8 + 3 * nc:
                raise SchemaChangedError("Segmento SOF JPEG inválido.")
            if marker == 0xC0 and prec != 8:
                raise SchemaChangedError("JPEG baseline SOF0 solo admite precisión de 8 bits.")
            if not (1 <= width <= _MAX_IMAGE_DIM and 1 <= height <= _MAX_IMAGE_DIM):
                raise SchemaChangedError(f"Dimensiones JPEG inválidas: {width}x{height}.")
            comps = {}
            comp_dqt = {}
            for i in range(nc):
                cid, hv, tq = struct.unpack(">BBB", seg[6 + i * 3 : 9 + i * 3])
                if cid in comps:
                    raise SchemaChangedError(
                        f"Identificador de componente duplicado en SOF JPEG: {cid}."
                    )
                h_s, v_s = hv >> 4, hv & 0x0F
                if h_s < 1 or v_s < 1:
                    raise SchemaChangedError("Factor de muestreo JPEG inválido.")
                if tq > 3:
                    raise SchemaChangedError("Identificador DQT en SOF JPEG inválido.")
                comps[cid] = (h_s, v_s)
                comp_dqt[cid] = tq
            has_sof = True
            sof_marker = marker
            sof_prec = prec
        elif marker == 0xDB:
            if not seg:
                raise SchemaChangedError("Segmento DQT JPEG vacío.")
            p = 0
            while p < len(seg):
                pq_tq = seg[p]
                pq, tq = pq_tq >> 4, pq_tq & 0x0F
                if pq not in (0, 1) or tq > 3:
                    raise SchemaChangedError("Cabecera DQT JPEG inválida.")
                tbl_bytes = 64 * (pq + 1)
                if p + 1 + tbl_bytes > len(seg):
                    raise SchemaChangedError("Tabla DQT JPEG truncada.")
                dqt_tables.add(tq)
                p += 1 + tbl_bytes
        elif marker == 0xC4:
            p = 0
            while p < len(seg):
                if p + 17 > len(seg):
                    raise SchemaChangedError("Tabla DHT JPEG truncada.")
                tcth = seg[p]
                tc, th = tcth >> 4, tcth & 0x0F
                if tc not in (0, 1) or th > 3:
                    raise SchemaChangedError("Identificador DHT JPEG inválido.")
                lengths = list(seg[p + 1 : p + 17])
                nsym = sum(lengths)
                if p + 17 + nsym > len(seg):
                    raise SchemaChangedError("Símbolos DHT JPEG truncados.")
                syms = seg[p + 17 : p + 17 + nsym]
                lut = _build_jpeg_fast_huffman(lengths, syms)
                if tc == 0:
                    dc_luts[th] = lut
                else:
                    ac_luts[th] = lut
                p += 17 + nsym
        elif marker == 0xDD:
            if len(seg) != 2:
                raise SchemaChangedError("Segmento DRI JPEG inválido.")
            dri = struct.unpack(">H", seg)[0]
        elif marker == 0xDA:
            if not has_sof:
                raise SchemaChangedError("Marcador SOS JPEG antes de SOF.")
            if seg_len < 6:
                raise SchemaChangedError("Segmento SOS JPEG truncado.")
            ns = seg[0]
            if not (1 <= ns <= len(comps)) or seg_len != 2 + 1 + 2 * ns + 3:
                raise SchemaChangedError("Segmento SOS JPEG malformado.")
            scan_comps: list[tuple[int, int, int]] = []
            for i in range(ns):
                cid = seg[1 + 2 * i]
                tdta = seg[2 + 2 * i]
                td, ta = tdta >> 4, tdta & 0x0F
                if cid not in comps:
                    raise SchemaChangedError("Componente SOS JPEG desconocido.")
                if sof_marker != 0xC3 and comp_dqt.get(cid) not in dqt_tables:
                    raise SchemaChangedError("Tabla de cuantización DQT JPEG ausente para SOS.")
                if sof_marker == 0xC0:
                    if td not in dc_luts or ta not in ac_luts:
                        raise SchemaChangedError("Tabla Huffman JPEG ausente para SOS.")
                    if cid in seen_scan_comps or any(c == cid for c, _, _ in scan_comps):
                        raise SchemaChangedError("Componente SOS JPEG duplicado en baseline.")
                scan_comps.append((cid, td, ta))
            for cid, _, _ in scan_comps:
                seen_scan_comps.add(cid)
            ss, se, ah_al = seg[1 + 2 * ns : 4 + 2 * ns]
            if sof_marker == 0xC0 and (ss != 0 or se != 63 or ah_al != 0):
                raise SchemaChangedError("Parámetros de escaneo SOS inválidos para JPEG baseline.")
            has_sos = True
            scan_start = pos + seg_len
            if scan_start >= len(data) - 1:
                raise SchemaChangedError("JPEG truncado tras SOS.")

            idx = scan_start
            seg_start = scan_start
            scan_segments: list[tuple[int, int]] = []
            entropy_bytes = 0
            rst_count = 0
            next_pos: int | None = None
            while idx < len(data):
                ff_idx = data.find(b"\xff", idx)
                if ff_idx == -1:
                    raise SchemaChangedError("JPEG sin marcador EOI tras los datos de imagen.")
                entropy_bytes += ff_idx - idx
                idx = ff_idx + 1
                while idx < len(data) and data[idx] == 0xFF:
                    idx += 1
                if idx >= len(data):
                    raise SchemaChangedError("JPEG truncado tras marcador 0xFF.")
                next_m = data[idx]
                if next_m == 0x00:
                    entropy_bytes += 1
                    idx += 1
                    continue
                if 0xD0 <= next_m <= 0xD7:
                    if dri == 0:
                        raise SchemaChangedError(
                            "Marcador de reinicio RST inesperado en JPEG sin DRI."
                        )
                    expected_rst = 0xD0 + (rst_count % 8)
                    if next_m != expected_rst:
                        raise SchemaChangedError(
                            f"Secuencia de marcador RST JPEG inválida: "
                            f"se esperaba 0x{expected_rst:02X} y llegó 0x{next_m:02X}."
                        )
                    rst_count += 1
                    scan_segments.append((seg_start, ff_idx))
                    seg_start = idx + 1
                    idx += 1
                    continue
                if next_m == 0xD9:
                    if entropy_bytes == 0:
                        raise SchemaChangedError("JPEG sin datos de imagen tras SOS.")
                    scan_segments.append((seg_start, ff_idx))
                    has_eoi = True
                    next_pos = idx + 1
                    break
                if next_m in _JPEG_POST_SCAN_MARKERS:
                    if entropy_bytes == 0:
                        raise SchemaChangedError("JPEG sin datos de imagen tras SOS.")
                    scan_segments.append((seg_start, ff_idx))
                    next_pos = ff_idx
                    break
                raise SchemaChangedError(
                    f"Marcador JPEG inválido en flujo de imagen: 0x{next_m:02X}."
                )

            if sof_marker == 0xC0 and sof_prec == 8 and ss == 0 and se == 63 and ah_al == 0:
                scan_uniform = _decode_jpeg_baseline_scan(
                    data,
                    scan_segments,
                    width,
                    height,
                    comps,
                    dc_luts,
                    ac_luts,
                    scan_comps,
                    dri,
                    check_blank=check_blank,
                )
                all_uniform = all_uniform and scan_uniform

            if has_eoi:
                break
            if next_pos is None:
                raise SchemaChangedError("JPEG sin marcador EOI tras los datos de imagen.")
            pos = next_pos
            continue
        pos += seg_len

    if not (has_sof and has_sos and has_eoi):
        raise SchemaChangedError("Estructura JPEG incompleta (falta SOF, SOS o EOI).")
    if sof_marker == 0xC0 and seen_scan_comps != set(comps):
        raise SchemaChangedError("Faltan componentes declarados en los escaneos JPEG baseline.")
    is_blank = None
    if check_blank and sof_marker == 0xC0 and sof_prec == 8 and width * height >= 2:
        is_blank = all_uniform
    return int(width), int(height), is_blank


def validate_jpeg_structure(data: bytes) -> tuple[int, int]:
    """Validate JPEG SOI, SOF, DQT, DHT, SOS entropy stream, and EOI marker."""
    width, height, _ = _inspect_jpeg(data, check_blank=False)
    return width, height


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
        for v in struct.unpack(endian + fmt_char * count, data[val_off : val_off + total_bytes])
    ]


def _tiff_directory(data: bytes) -> tuple[str, dict[int, tuple[int, int, bytes]]]:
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

    return endian, tags


def verify_geotiff(
    data: bytes, bounds: list[float], resolution: int, width: int, height: int
) -> bool:
    endian, tags = _tiff_directory(data)
    crs = None
    if 34735 in tags:
        keys = _read_tiff_uint_array(data, endian, *tags[34735])
        if len(keys) < 4 or len(keys) < 4 + 4 * keys[3]:
            raise SchemaChangedError("Directorio GeoTIFF incompleto.")
        for i in range(4, 4 + 4 * keys[3], 4):
            key, location, count, value = keys[i : i + 4]
            if key == 3072 and location == 0 and count == 1:
                crs = value
                if crs not in (25830, 32767):
                    raise SchemaChangedError("CRS del GeoTIFF incompatible con EPSG:25830.")
    if not {33550, 33922} <= tags.keys():
        return False

    def doubles(tag: int, n: int) -> tuple[float, ...]:
        typ, count, raw = tags[tag]
        offset = struct.unpack(endian + "I", raw)[0]
        if typ != 12 or count < n or offset + count * 8 > len(data):
            raise SchemaChangedError("Georreferenciación TIFF inválida.")
        return tuple(float(x) for x in struct.unpack_from(endian + "d" * n, data, offset))

    dx, dy = doubles(33550, 2)
    col, j, _, x, y, _ = doubles(33922, 6)
    if (
        width <= 0
        or height <= 0
        or not all(math.isfinite(v) for v in (dx, dy, col, j, x, y))
        or dx <= 0
        or dy <= 0
    ):
        raise SchemaChangedError("Extensión o resolución GeoTIFF incompatible con la petición.")
    expected_dx = (bounds[2] - bounds[0]) / width
    expected_dy = (bounds[3] - bounds[1]) / height
    tol = max(0.01, resolution * 1e-4)

    def valid_scale(step: float, expected_step: float) -> bool:
        return abs(step - resolution) <= 0.001 or (
            abs(step - expected_step) <= tol and step <= resolution * 2.0
        )

    left, top = x - col * dx, y + j * dy
    actual = [left, top - height * dy, left + width * dx, top]
    if not (valid_scale(dx, expected_dx) and valid_scale(dy, expected_dy)) or not all(
        abs(a - b) <= resolution * 1.5 for a, b in zip(actual, bounds, strict=True)
    ):
        raise SchemaChangedError("Extensión o resolución GeoTIFF incompatible con la petición.")
    return crs == 25830


def validate_tiff_structure(data: bytes) -> tuple[int, int]:
    endian, tags = _tiff_directory(data)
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


def _is_blank_jpeg(data: bytes) -> bool | None:
    """Return True if a baseline SOF0 JPEG has uniform DC and zero AC across all scans."""
    try:
        _, _, is_blank = _inspect_jpeg(data, check_blank=True)
    except SchemaChangedError:
        return None
    return is_blank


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


def _is_blank_png(data: bytes) -> bool | None:
    """Return True if a non-interlaced 8-bit PNG has uniform pixels or all-zero alpha."""
    pos = 8
    width = 0
    height = 0
    bit_depth = 0
    color_type = -1
    interlace = 0
    idat_chunks: list[bytes] = []
    trns_payload: bytes | None = None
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
        elif ctype == b"tRNS":
            trns_payload = payload
        elif ctype == b"IDAT":
            idat_chunks.append(payload)
        elif ctype == b"IEND":
            break
        pos += 12 + length

    bpp_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if interlace != 0 or bit_depth != 8 or color_type not in bpp_map or not idat_chunks:
        return None

    bpp = bpp_map[color_type]
    has_alpha = (color_type in (4, 6)) or (
        color_type == 3 and trns_payload is not None and 0 in trns_payload
    )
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

    try:
        for y in range(height):
            while len(pending) < stride:
                if decompressor.unconsumed_tail and not decompressor.eof:
                    prev_tail = decompressor.unconsumed_tail
                    piece = decompressor.decompress(prev_tail, stride - len(pending))
                    if not piece and len(decompressor.unconsumed_tail) >= len(prev_tail):
                        return False
                elif chunk_idx < len(idat_chunks) and not decompressor.eof:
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

            if all_transparent:
                if color_type == 3 and trns_payload is not None:
                    if any(idx >= len(trns_payload) or trns_payload[idx] != 0 for idx in recon):
                        all_transparent = False
                elif any(recon[i] != 0 for i in range(bpp - 1, row_bytes, bpp)):
                    all_transparent = False

            if not all_uniform and not all_transparent:
                return False

            prev_row = recon
    except zlib.error as exc:
        raise SchemaChangedError(
            "Flujo comprimido IDAT de PNG corrupto.",
            detail=str(exc),
        ) from exc

    if all_transparent:
        return True
    return all_uniform and width * height >= 2


def blank_status(data: bytes, mime: str) -> bool | None:
    """Detect uniform/blank WMS tiles by inspecting decoded PNG pixels or JPEG MCUs."""
    if mime == "image/jpeg":
        return _is_blank_jpeg(data)
    if mime == "image/png":
        return _is_blank_png(data)
    return None


def is_blank_image(data: bytes, mime: str) -> bool:
    """Only reject images with confirmed uniformity or transparency."""
    return blank_status(data, mime) is True


def atlas_pixels(data: bytes) -> tuple[str, float, list[float]]:
    """Fingerprint a validated 8-bit atlas PNG and estimate its near-white background."""
    import hashlib

    width, height, depth, kind, _, _, interlaced = struct.unpack_from(">IIBBBBB", data, 16)
    if depth != 8 or interlaced or max(width, height) > 960:
        raise SchemaChangedError("Formato PNG no compatible con el análisis del atlas.")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[kind]
    stride = 1 + width * channels
    palette = b""
    trns = b""
    compressed = bytearray()
    position = 8
    while position + 12 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, position)
        payload = data[position + 8 : position + 8 + size]
        if tag == b"IDAT":
            compressed.extend(payload)
        elif tag == b"PLTE":
            palette = payload
        elif tag == b"tRNS":
            trns = payload
        elif tag == b"IEND":
            break
        position += size + 12
    raw = zlib.decompressobj().decompress(compressed, height * stride + 1)
    if len(raw) != height * stride:
        raise SchemaChangedError("Longitud incorrecta de raster PNG.")
    digest = hashlib.sha256(data[16:24])
    previous = bytes(stride - 1)
    opaque = b"\xff" * width
    background = 0
    # Mean channel intensity on a coarse grid, independent of PNG compression.
    cols, rows = min(width, 32), min(height, 32)
    cells = [0] * (cols * rows)
    spans = [(i * width // cols, (i + 1) * width // cols) for i in range(cols)]
    white = bytes([0] * 254 + [1, 1])
    transparent = bytes([1] + [0] * 255)
    for pos in range(0, len(raw), stride):
        line = _reconstruct_png_row(raw[pos], raw[pos + 1 : pos + stride], previous, channels)
        if line is None:
            raise SchemaChangedError("Filtro de imagen no reconocido.")
        previous = line
        if kind == 3:
            if max(line) >= len(palette) // 3:
                raise SchemaChangedError("Índice de color fuera de paleta.")
            red, green, blue = (line.translate(palette[i::3].ljust(256, b"\x00")) for i in range(3))
            alpha = line.translate(trns.ljust(256, b"\xff"))
        else:
            if kind in (0, 4):
                red = green = blue = line[::channels]
            else:
                red, green, blue = (line[i::channels] for i in range(3))
            alpha = line[channels - 1 :: channels] if kind in (4, 6) else opaque
            if trns and kind in (0, 2):
                key = trns[1::2]
                alpha = bytes(
                    0 if line[i : i + channels] == key else 255
                    for i in range(0, len(line), channels)
                )
        for plane in (red, green, blue, alpha):
            digest.update(plane)
        y = pos // stride
        offset = ((y + 1) * rows - 1) // height * cols
        for i, (left, right) in enumerate(spans):
            cells[offset + i] += (
                sum(red[left:right]) + sum(green[left:right]) + sum(blue[left:right])
            )
        mask = int.from_bytes(alpha.translate(transparent), "big")
        near_white = int.from_bytes(red.translate(white), "big")
        for plane in (green, blue):
            near_white &= int.from_bytes(plane.translate(white), "big")
        background += (mask | near_white).bit_count()
    means = [
        cells[y * cols + i] / ((right - left) * ((y + 1) * height // rows - y * height // rows) * 3)
        for y in range(rows)
        for i, (left, right) in enumerate(spans)
    ]
    return digest.hexdigest(), background / (width * height), means
