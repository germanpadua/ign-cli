# SPDX-License-Identifier: MIT
"""HTTP client with polite retries, structural validation, redirects, and cache."""

from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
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
from ign_cli.images import (
    _is_blank_jpeg,
    _is_blank_png,
    detect_image_mime,
    is_blank_image,
    read_image_dimensions,
    validate_jpeg_structure,
    validate_png_structure,
    validate_tiff_structure,
)
from ign_cli.output import record_diagnostic

__all__ = [
    "HttpClient",
    "HttpResponse",
    "_is_blank_jpeg",
    "_is_blank_png",
    "detect_image_mime",
    "extract_xml_exception",
    "is_blank_image",
    "read_image_dimensions",
    "validate_image_response",
    "validate_jpeg_structure",
    "validate_json_response",
    "validate_png_structure",
    "validate_tiff_structure",
    "validate_xml_response",
]

_RETRYABLE_STATUSES = frozenset({429, 502, 503, 504})
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_RETRY_BACKOFF_S = (1.0, 2.0, 4.0)
_MAX_RETRY_AFTER_S = 10.0
_MAX_REDIRECTS = 5
_OFFICIAL_HOST_SUFFIXES = (".ign.es", ".idee.es", ".cnig.es")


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

    requests: tuple[dict[str, Any], ...] = ()
    received_bytes: int | None = None

    def without_body(self) -> HttpResponse:
        """Preserve response metadata after a binary payload has been consumed."""
        return replace(self, content=b"", received_bytes=len(self.content))

    @classmethod
    def aggregate(cls, responses: list[HttpResponse]) -> HttpResponse:
        if len(responses) == 1:
            return responses[0]
        return replace(
            responses[-1],
            elapsed_ms=sum(r.elapsed_ms for r in responses),
            cached=all(r.cached for r in responses),
            retrieved_at=min((r.retrieved_at for r in responses if r.retrieved_at), default=""),
            requests=tuple(r.provenance_dict() for r in responses),
        )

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
            "bytes": sum(r["bytes"] for r in self.requests)
            if self.requests
            else (self.received_bytes if self.received_bytes is not None else len(self.content)),
            **({"requests": list(self.requests)} if self.requests else {}),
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
    except (ValueError, RecursionError) as exc:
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

    mime = detect_image_mime(resp.content)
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

    try:
        if mime == "image/png":
            dims = validate_png_structure(resp.content)
        elif mime == "image/jpeg":
            dims = validate_jpeg_structure(resp.content)
        else:
            dims = validate_tiff_structure(resp.content)
    except SchemaChangedError as exc:
        if not exc.upstream:
            exc.upstream = {"http_status": resp.status_code, "url": resp.url}
        raise

    if len(resp.content) < min_bytes:
        raise NoDataError(
            "La imagen devuelta no contiene cobertura útil (tesela vacía).",
            detail=f"{len(resp.content)} bytes (< {min_bytes} B)",
            upstream={"http_status": resp.status_code, "url": resp.url},
        )
    return mime, dims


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
        if self.cache is not None and self.cache.enabled and resp.cache_key is not None:
            self.cache.delete(resp.cache_key)

    def _record_diag(self, resp: HttpResponse) -> None:
        if self.config.verbose and not self.config.quiet:
            parsed = urlparse(resp.url)
            entry = {
                "method": resp.method,
                "host": parsed.hostname or "",
                "path": parsed.path,
                "http_status": resp.status_code,
                "elapsed_ms": resp.elapsed_ms,
                "cached": resp.cached,
            }
            self.diagnostics.append(entry)
            record_diagnostic(entry)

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
        detail = (
            extract_xml_exception(resp.content)
            or resp.content[:240].decode("utf-8", errors="replace").strip()
        )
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
        cache_active = cache_ttl_s > 0 and self.cache is not None and self.cache.enabled
        cache_key: str | None = None
        if cache_active and self.cache is not None:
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
                    self._record_diag(resp)
                    last_resp = resp
                    raw_headers = httpx.Headers(resp.headers)
                    self._sleep(self._backoff_for_attempt(attempt, raw_headers))
                    continue

                if not (200 <= resp.status_code < 300):
                    self._record_diag(resp)
                    raise self._map_http_error(resp)

                self._record_diag(resp)

                if validator is not None:
                    validator(resp)

                if cache_active and cache_key is not None and self.cache is not None:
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

    def get_image_with_dimensions(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        min_bytes: int = 100,
        expected_mime: str | None = None,
        cache_ttl_s: int = 0,
        max_bytes: int | None = None,
    ) -> tuple[str, tuple[int, int], HttpResponse]:
        """GET binary image with Content-Type, structural, and empty-tile validation."""
        holder: list[tuple[str, tuple[int, int]]] = []

        def _val(r: HttpResponse) -> None:
            holder.clear()
            mime, dims = validate_image_response(
                r, min_bytes=min_bytes, expected_mime=expected_mime
            )
            holder.append((mime, dims))

        resp = self.request(
            "GET",
            url,
            params=params,
            accept="image/*",
            cache_ttl_s=cache_ttl_s,
            max_bytes=max_bytes if max_bytes is not None else self.config.max_binary_bytes,
            validator=_val,
        )
        mime, dims = holder[0]
        return mime, dims, resp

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
        mime, _dims, resp = self.get_image_with_dimensions(
            url,
            params=params,
            min_bytes=min_bytes,
            expected_mime=expected_mime,
            cache_ttl_s=cache_ttl_s,
            max_bytes=max_bytes,
        )
        return mime, resp
