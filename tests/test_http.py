# SPDX-License-Identifier: MIT
"""Unit tests for HttpClient retries, semantic validation, caching, and size caps."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import httpx
import pytest

from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.errors import (
    BlockedError,
    NoDataError,
    RateLimitedError,
    RequestTimeoutError,
    SchemaChangedError,
    UpstreamError,
)
from ign_cli.http import HttpClient, is_blank_image, read_image_dimensions
from tests.image_helpers import make_jpeg, make_png, make_tiff


def _make_client(
    handler: object,
    tmp_path: Path,
    *,
    retries: int = 2,
    use_cache: bool = True,
    max_json_bytes: int = 5 * 1024 * 1024,
    max_binary_bytes: int = 20 * 1024 * 1024,
) -> tuple[HttpClient, list[float]]:
    sleeps: list[float] = []
    cfg = Config(
        retries=retries,
        no_cache=not use_cache,
        cache_dir=tmp_path,
        max_json_bytes=max_json_bytes,
        max_binary_bytes=max_binary_bytes,
    )
    cache = DiskCache(tmp_path, enabled=use_cache)
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    client = HttpClient(cfg, cache=cache, transport=transport, sleep_fn=sleeps.append)
    return client, sleeps


def test_json_success_and_cache_hit(tmp_path: Path) -> None:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return httpx.Response(200, json={"id": "GetElevacion", "values": [17.26]})

    client, _ = _make_client(handler, tmp_path)
    with client:
        data1, resp1 = client.post_json(
            "https://api-processes.idee.es/processes/getElevation/execution",
            json_body={"inputs": {"geom": "POINT(-2.46 36.84)", "formato": "wkt"}},
            cache_ttl_s=3600,
        )
        data2, resp2 = client.post_json(
            "https://api-processes.idee.es/processes/getElevation/execution",
            json_body={"inputs": {"geom": "POINT(-2.46 36.84)", "formato": "wkt"}},
            cache_ttl_s=3600,
        )

    assert calls[0] == 1
    assert data1 == data2 == {"id": "GetElevacion", "values": [17.26]}
    assert resp1.cached is False
    assert resp2.cached is True


def test_http_200_invalid_parameter_not_cached(tmp_path: Path) -> None:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return httpx.Response(
            200,
            json={"code": "InvalidParameterValue", "description": "Error updating job"},
        )

    client, _ = _make_client(handler, tmp_path)
    with client:
        for _ in range(2):
            with pytest.raises(UpstreamError) as exc_info:
                client.post_json(
                    "https://api-processes.idee.es/processes/getElevation/execution",
                    json_body={"inputs": {}},
                    cache_ttl_s=3600,
                )
            assert exc_info.value.exit_code == 5
    assert calls[0] == 2


def test_remote_protocol_error_retries_and_succeeds(tmp_path: Path) -> None:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
        return httpx.Response(200, json={"id": "GetElevacion", "values": [17.26]})

    client, sleeps = _make_client(handler, tmp_path)
    with client:
        data, _ = client.post_json(
            "https://api-processes.idee.es/processes/getElevation/execution",
            json_body={"inputs": {}},
        )
    assert calls[0] == 2
    assert sleeps == [1.0]
    assert data["values"] == [17.26]


def test_rate_limit_retry_after_and_exhaustion(tmp_path: Path) -> None:
    calls = [0]

    def handler_recover(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        if calls[0] == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, text="slow down")
        return httpx.Response(200, json={"ok": True})

    client, sleeps = _make_client(handler_recover, tmp_path, retries=1)
    with client:
        data, _ = client.get_json("https://example.org/items")
    assert data == {"ok": True}
    assert sleeps == [2.0]

    def handler_always_429(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="rate limited")

    client2, _ = _make_client(handler_always_429, tmp_path, retries=1)
    with client2, pytest.raises(RateLimitedError) as exc_info:
        client2.get_json("https://example.org/items")
    assert exc_info.value.exit_code == 6


def test_http_403_blocked_without_retry(tmp_path: Path) -> None:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return httpx.Response(403, text="Forbidden")

    client, sleeps = _make_client(handler, tmp_path, retries=2)
    with client, pytest.raises(BlockedError) as exc_info:
        client.get_json("https://centrodedescargas.cnig.es/initDescargaDir")
    assert exc_info.value.exit_code == 6
    assert calls[0] == 1
    assert sleeps == []


def test_wms_200_xml_exception_and_empty_tile(tmp_path: Path) -> None:
    xml_err = (
        b"<?xml version='1.0' encoding='UTF-8'?>"
        b"<ServiceExceptionReport version='1.3.0'>"
        b"<ServiceException>WIDTH and HEIGHT must be between 1 and 4096 pixels</ServiceException>"
        b"</ServiceExceptionReport>"
    )

    def handler_xml(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "text/xml"}, content=xml_err)

    client, _ = _make_client(handler_xml, tmp_path)
    with client, pytest.raises(UpstreamError) as exc_info:
        client.get_image("https://www.ign.es/wms-inspire/pnoa-ma", cache_ttl_s=3600)
    assert "4096" in (exc_info.value.detail or "")

    empty_jpeg = make_jpeg(128, 128, pad_to=379)
    assert len(empty_jpeg) == 379

    def handler_empty_tile(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=empty_jpeg)

    client2, _ = _make_client(handler_empty_tile, tmp_path)
    with client2, pytest.raises(NoDataError) as exc_info2:
        client2.get_image("https://www.ign.es/wms/pnoa-historico", min_bytes=1000)
    assert exc_info2.value.exit_code == 3


def test_valid_image_magic_and_invalid_magic(tmp_path: Path) -> None:
    png_bytes = make_png(64, 64)

    def handler_png(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=png_bytes)

    client, _ = _make_client(handler_png, tmp_path)
    with client:
        mime, resp = client.get_image("https://www.ign.es/wms-inspire/ign-base", min_bytes=1)
    assert mime == "image/png"
    assert resp.content == png_bytes

    def handler_garbage(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "application/octet-stream"},
            content=b"bad" * 50,
        )

    client2, _ = _make_client(handler_garbage, tmp_path)
    with client2, pytest.raises(SchemaChangedError) as exc_info:
        client2.get_image("https://www.ign.es/wms-inspire/ign-base")
    assert exc_info.value.exit_code == 7


def test_streaming_size_cap_and_timeout(tmp_path: Path) -> None:
    def handler_huge(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b'{"x": "' + b"a" * 500 + b'"}')

    client, _ = _make_client(handler_huge, tmp_path, max_json_bytes=128)
    with client, pytest.raises(UpstreamError) as exc_info:
        client.get_json("https://api-features.ign.es/collections/administrativeunit/items")
    assert exc_info.value.exit_code == 5

    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    client2, sleeps = _make_client(handler_timeout, tmp_path, retries=1)
    with client2, pytest.raises(RequestTimeoutError) as exc_info2:
        client2.get_json("https://api-processes.idee.es/")
    assert exc_info2.value.exit_code == 4
    assert sleeps == [1.0]


def test_image_content_type_and_expected_mime_validation(tmp_path: Path) -> None:
    png_bytes = make_png(8, 8)

    def handler_text_plain(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "text/plain"}, content=png_bytes)

    client1, _ = _make_client(handler_text_plain, tmp_path)
    with client1, pytest.raises(SchemaChangedError) as exc_info:
        client1.get_image("https://www.ign.es/wms-inspire/ign-base", min_bytes=1)
    assert exc_info.value.exit_code == 7

    def handler_png(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=png_bytes)

    client2, _ = _make_client(handler_png, tmp_path)
    with client2, pytest.raises(SchemaChangedError) as exc_info2:
        client2.get_image(
            "https://www.ign.es/wms-inspire/ign-base",
            min_bytes=1,
            expected_mime="image/jpeg",
        )
    assert exc_info2.value.exit_code == 7


def test_connect_timeout_capped_to_total_timeout(tmp_path: Path) -> None:
    cfg = Config(timeout_s=1.0, connect_timeout_s=10.0, no_cache=True, cache_dir=tmp_path)
    with HttpClient(cfg) as client:
        assert client._client.timeout.connect == 1.0
        assert client._client.timeout.read == 1.0


def test_corrupt_cache_entry_is_evicted_and_refetched(tmp_path: Path) -> None:
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return httpx.Response(200, json={"ok": True})

    cfg = Config(no_cache=False, cache_dir=tmp_path, retries=0)
    cache = DiskCache(tmp_path, enabled=True)
    key = cache.make_key("GET", "https://example.org/data")
    cache.set(key, b"{corrupt-json", ttl_s=3600, content_type="application/json")

    transport = httpx.MockTransport(handler)
    with HttpClient(cfg, cache=cache, transport=transport, sleep_fn=lambda _: None) as client:
        data, resp = client.get_json("https://example.org/data", cache_ttl_s=3600)

    assert calls[0] == 1
    assert data == {"ok": True}
    assert resp.cached is False


def test_read_image_dimensions_png_and_tiff() -> None:
    assert read_image_dimensions(make_png(64, 32)) == (64, 32)
    assert read_image_dimensions(make_jpeg(32, 16)) == (32, 16)
    assert read_image_dimensions(make_tiff(34, 44)) == (34, 44)
    assert read_image_dimensions(b"not-an-image") is None

    for truncated in (b"II*\x00", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", b"\xff\xd8\xff\xc0"):
        with pytest.raises(SchemaChangedError):
            read_image_dimensions(truncated)


def test_is_blank_image_jpeg_and_png() -> None:
    assert is_blank_image(make_jpeg(64, 64, blank=True), "image/jpeg") is True
    assert is_blank_image(make_jpeg(64, 64, blank=False), "image/jpeg") is False
    assert is_blank_image(make_jpeg(1, 1, blank=True), "image/jpeg") is False

    assert is_blank_image(make_png(64, 64, blank=True), "image/png") is True
    assert is_blank_image(make_png(64, 64, blank=False), "image/png") is False

    # All-transparent RGBA PNG with varying RGB bytes must be detected as blank
    def _chunk(ctype: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + ctype
            + payload
            + struct.pack(">I", zlib.crc32(ctype + payload) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0)
    raw = (b"\x00\x10\x20\x30\x00\x40\x50\x60\x00") * 2
    transparent_png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )
    assert is_blank_image(transparent_png, "image/png") is True
