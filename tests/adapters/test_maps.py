# SPDX-License-Identifier: MIT
"""Offline contract tests for MapsAdapter against trimmed real fixtures."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from tests.image_helpers import make_jpeg, make_png

from ign_cli.adapters.maps import MapsAdapter, parse_size, resolve_historic_layer
from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.errors import NoDataError, SchemaChangedError, UpstreamError, UsageError
from ign_cli.geo import parse_bbox
from ign_cli.http import HttpClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _make_client(handler: object, tmp_path: Path) -> HttpClient:
    cfg = Config(no_cache=True, cache_dir=tmp_path, retries=1)
    cache = DiskCache(tmp_path, enabled=False)
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return HttpClient(cfg, cache=cache, transport=transport, sleep_fn=lambda _: None)


def test_parse_size_and_resolve_historic_layer() -> None:
    assert parse_size("1024x768") == (1024, 768)
    assert parse_size("512X512") == (512, 512)
    assert parse_size("4096x4096") == (4096, 4096)

    for bad in ("5000x5000", "0x100", "1024", "abcxdef"):
        with pytest.raises(UsageError):
            parse_size(bad)

    assert resolve_historic_layer("2020") == "PNOA2020"
    assert resolve_historic_layer("AMS_1956-1957") == "AMS_1956-1957"


def test_build_getmap_request_axis_order() -> None:
    bbox_4326 = parse_bbox("-2.50,36.80,-2.42,36.88", crs="EPSG:4326")
    _, p4326 = MapsAdapter.build_getmap_request(
        "https://www.ign.es/wms-inspire/ign-base", "IGNBaseTodo", bbox_4326, 512, 512
    )
    assert p4326["CRS"] == "EPSG:4326"
    assert p4326["BBOX"] == "36.8,-2.5,36.88,-2.42"

    bbox_25830 = parse_bbox("439800,4474600,440000,4474800", crs="EPSG:25830")
    _, p25830 = MapsAdapter.build_getmap_request(
        "https://www.ign.es/wms-inspire/ign-base", "IGNBaseTodo", bbox_25830, 512, 512
    )
    assert p25830["CRS"] == "EPSG:25830"
    assert p25830["BBOX"] == "439800.0,4474600.0,440000.0,4474800.0"

    bbox_crs84 = parse_bbox("-2.50,36.80,-2.42,36.88", crs="CRS84")
    _, pcrs84 = MapsAdapter.build_getmap_request(
        "https://www.ign.es/wms-inspire/ign-base", "IGNBaseTodo", bbox_crs84, 512, 512
    )
    assert pcrs84["CRS"] == "CRS:84"
    assert pcrs84["BBOX"] == "-2.5,36.8,-2.42,36.88"


def test_get_map_valid_and_http_200_xml_exception(tmp_path: Path) -> None:
    png_bytes = make_png(512, 512)
    xml_err = (FIXTURES / "2026-12-17_wms_service_exception_5000.xml").read_bytes()

    def handler_ok(request: httpx.Request) -> httpx.Response:
        assert request.url.params["LAYERS"] == "IGNBaseTodo"
        assert request.url.params["BBOX"] == "36.8,-2.5,36.88,-2.42"
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=png_bytes)

    bbox = parse_bbox("-2.50,36.80,-2.42,36.88")
    with _make_client(handler_ok, tmp_path) as client:
        data, mime, layer, _ = MapsAdapter(client).get_map(bbox, width=512, height=512)
    assert data == png_bytes
    assert mime == "image/png"
    assert layer == "IGNBaseTodo"

    def handler_xml(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "text/xml"}, content=xml_err)

    with _make_client(handler_xml, tmp_path) as client, pytest.raises(UpstreamError) as exc_info:
        MapsAdapter(client).get_map(bbox)
    assert exc_info.value.exit_code == 5
    assert "4096" in (exc_info.value.detail or "")


def test_get_ortho_current_historic_and_empty_tile(tmp_path: Path) -> None:
    valid_jpeg = make_jpeg(1024, 768, pad_to=12000)
    empty_jpeg = make_jpeg(1024, 768, blank=True)

    def handler(request: httpx.Request) -> httpx.Response:
        layer = request.url.params.get("LAYERS")
        if layer == "PNOA2022":
            return httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=empty_jpeg)
        return httpx.Response(200, headers={"Content-Type": "image/jpeg"}, content=valid_jpeg)

    bbox = parse_bbox("-3.72,40.40,-3.68,40.43")
    with _make_client(handler, tmp_path) as client:
        adapter = MapsAdapter(client)
        _, mime_cur, layer_cur, _ = adapter.get_ortho(bbox)
        assert mime_cur == "image/jpeg"
        assert layer_cur == "OI.OrthoimageCoverage"

        _, _, layer_2020, _ = adapter.get_ortho(bbox, year="2020")
        assert layer_2020 == "PNOA2020"

        with pytest.raises(NoDataError) as exc_info:
            adapter.get_ortho(bbox, year="2022")
        assert exc_info.value.exit_code == 3


def test_list_historic_layers(tmp_path: Path) -> None:
    caps_xml = (FIXTURES / "2026-12-17_pnoa_historico_caps_trimmed.xml").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["REQUEST"] == "GetCapabilities"
        return httpx.Response(200, headers={"Content-Type": "text/xml"}, content=caps_xml)

    with _make_client(handler, tmp_path) as client:
        layers, _ = MapsAdapter(client).list_historic_layers()

    names = [item["layer"] for item in layers]
    assert names == ["PNOA2024", "PNOA2020", "AMS_1956-1957", "Nacional_1981-1986"]
    assert layers[0]["year"] == 2024
    assert layers[1]["year"] == 2020
    assert "year" not in layers[2]


def test_get_ortho_small_valid_tiles_and_blank_content_detection(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        layer = request.url.params.get("LAYERS")
        width = int(request.url.params.get("WIDTH", "128"))
        fmt = request.url.params.get("FORMAT", "image/jpeg")
        if fmt == "image/png":
            is_blank = layer == "PNOA2022"
            return httpx.Response(
                200,
                headers={"Content-Type": "image/png"},
                content=make_png(width, width, blank=is_blank),
            )
        if layer == "PNOA2020":
            size = {1: 285, 32: 486, 64: 946}[width]
            return httpx.Response(
                200,
                headers={"Content-Type": "image/jpeg"},
                content=make_jpeg(width, width, pad_to=size, blank=False),
            )
        # Blank tile even when padded with large metadata/APP0 segments
        return httpx.Response(
            200,
            headers={"Content-Type": "image/jpeg"},
            content=make_jpeg(width, width, pad_to=2500, blank=True),
        )

    bbox = parse_bbox("-3.72,40.40,-3.68,40.43")
    with _make_client(handler, tmp_path) as client:
        adapter = MapsAdapter(client)
        data_1, _, _, _ = adapter.get_ortho(bbox, year="2020", width=1, height=1)
        assert len(data_1) == 285
        data_32, _, _, _ = adapter.get_ortho(bbox, year="2020", width=32, height=32)
        assert len(data_32) == 486
        data_64, _, _, _ = adapter.get_ortho(bbox, year="2020", width=64, height=64)
        assert len(data_64) == 946

        for sz in (4, 8, 64, 128, 512):
            with pytest.raises(NoDataError):
                adapter.get_ortho(bbox, year="2022", width=sz, height=sz)

        # Current PNOA also rejects blank tiles (e.g. open ocean with no coverage)
        with pytest.raises(NoDataError):
            adapter.get_ortho(bbox, year=None, width=64, height=64)

        # PNG blank vs valid detection
        png_valid, _, _, _ = adapter.get_ortho(
            bbox, year="2020", width=64, height=64, img_format="png"
        )
        assert png_valid.startswith(b"\x89PNG")
        with pytest.raises(NoDataError):
            adapter.get_ortho(bbox, year="2022", width=64, height=64, img_format="png")


def test_list_historic_layers_rejects_non_wms_xml_root(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "text/xml"},
            content=b"<html><body>Error</body></html>",
        )

    with _make_client(handler, tmp_path) as client, pytest.raises(SchemaChangedError):
        MapsAdapter(client).list_historic_layers()
