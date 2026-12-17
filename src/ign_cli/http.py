# SPDX-License-Identifier: MIT
"""HTTP client with polite retries, semantic body validation, and size caps."""

from __future__ import annotations

import json
import struct
import sys
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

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
_RETRY_BACKOFF_S = (1.0, 2.0, 4.0)
_MAX_RETRY_AFTER_S = 10.0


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
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    return None


def read_image_dimensions(data: bytes) -> tuple[int, int] | None:
    """Best-effort PNG or TIFF (width, height) extraction using stdlib struct."""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    if data[:4] in (b"II*\x00", b"MM\x00*") and len(data) >= 8:
        endian = "<" if data[:2] == b"II" else ">"
        ifd_off = struct.unpack(endian + "I", data[4:8])[0]
        if ifd_off + 2 > len(data):
            return None
        n_entries = struct.unpack(endian + "H", data[ifd_off : ifd_off + 2])[0]
        dims: dict[int, int] = {}
        for idx in range(n_entries):
            off = ifd_off + 2 + idx * 12
            if off + 12 > len(data):
                break
            tag, typ, _count, val = struct.unpack(endian + "HHI4s", data[off : off + 12])
            if tag in (256, 257):
                if typ == 3:
                    dims[tag] = int(struct.unpack(endian + "H", val[:2])[0])
                elif typ == 4:
                    dims[tag] = int(struct.unpack(endian + "I", val)[0])
        if 256 in dims and 257 in dims:
            return dims[256], dims[257]
    return None


def validate_image_response(
    resp: HttpResponse,
    *,
    min_bytes: int = 100,
    expected_mime: str | None = None,
) -> str:
    """Validate Content-Type, magic bytes, expected MIME, and empty tiles."""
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

    if len(resp.content) < min_bytes:
        raise NoDataError(
            "La imagen devuelta no contiene cobertura útil (tesela vacía).",
            detail=f"{len(resp.content)} bytes (< {min_bytes} B)",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )
    return mime


def validate_xml_response(resp: HttpResponse) -> ET.Element:
    """Parse XML and reject OGC ServiceExceptionReport/ExceptionReport payloads."""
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


class HttpClient:
    """Polite synchronous HTTP client with retries, caching, and streaming caps."""

    def __init__(
        self,
        config: Config,
        *,
        cache: DiskCache | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.cache = cache
        self._sleep = sleep_fn
        timeout = httpx.Timeout(
            config.timeout_s,
            connect=min(config.timeout_s, config.connect_timeout_s),
        )
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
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
                )
                try:
                    if validator is not None:
                        validator(cached_resp)
                except IgnCliError:
                    self.cache.delete(cache_key)
                else:
                    if self.config.verbose and not self.config.quiet:
                        sys.stderr.write(
                            f"[ign-cli] {cached_resp.method} {cached_resp.url} -> "
                            f"{cached_resp.status_code} (0 ms, cached=True)\n"
                        )
                    return cached_resp

        req_headers = dict(headers or {})
        if accept is not None and "Accept" not in req_headers:
            req_headers["Accept"] = accept
        byte_limit = max_bytes if max_bytes is not None else self.config.max_json_bytes

        last_exc: Exception | None = None
        last_resp: HttpResponse | None = None

        for attempt in range(self.config.retries + 1):
            t0 = time.monotonic()
            try:
                with self._client.stream(
                    method.upper(),
                    url,
                    params=params,
                    json=json_body,
                    headers=req_headers,
                ) as raw_resp:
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
                    body = b"".join(chunks)
                    resp = HttpResponse(
                        status_code=raw_resp.status_code,
                        content=body,
                        headers=dict(raw_resp.headers),
                        url=str(raw_resp.url),
                        method=method.upper(),
                        elapsed_ms=elapsed_ms,
                        cached=False,
                    )

                    if (
                        raw_resp.status_code in _RETRYABLE_STATUSES
                        and attempt < self.config.retries
                    ):
                        last_resp = resp
                        self._sleep(self._backoff_for_attempt(attempt, raw_resp.headers))
                        continue

                    if not (200 <= raw_resp.status_code < 300):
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
                    if self.config.verbose and not self.config.quiet:
                        sys.stderr.write(
                            f"[ign-cli] {resp.method} {resp.url} -> "
                            f"{resp.status_code} ({resp.elapsed_ms} ms, cached=False)\n"
                        )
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
        """GET binary image with Content-Type, magic-byte, and empty-tile validation."""
        holder: list[str] = []

        def _val(r: HttpResponse) -> None:
            holder.clear()
            holder.append(
                validate_image_response(r, min_bytes=min_bytes, expected_mime=expected_mime)
            )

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
