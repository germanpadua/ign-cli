# SPDX-License-Identifier: MIT
"""Offline contract tests for WcsAdapter against trimmed real fixtures."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from tests.image_helpers import make_tiff

from ign_cli.adapters.wcs import WcsAdapter, estimate_wcs_dimensions, resolve_coverage
from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.errors import SchemaChangedError, UpstreamError, UsageError
from ign_cli.geo import parse_bbox
from ign_cli.http import HttpClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _make_client(handler: object, tmp_path: Path) -> HttpClient:
    cfg = Config(no_cache=True, cache_dir=tmp_path, retries=1)
    cache = DiskCache(tmp_path, enabled=False)
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return HttpClient(cfg, cache=cache, transport=transport, sleep_fn=lambda _: None)


def test_resolve_coverage_and_dimensions() -> None:
    host, url, cov = resolve_coverage("mdt", 25)
    assert host == "servicios.idee.es"
    assert cov == "Elevacion25830_25"

    host_mds, _, cov_mds = resolve_coverage("mds", 5)
    assert host_mds == "wcs-mds.idee.es"
    assert cov_mds == "mds05"

    with pytest.raises(UsageError):
        resolve_coverage("mds", 25)

    small = parse_bbox("439800,4474600,440000,4474800", crs="EPSG:25830")
    assert estimate_wcs_dimensions(small, 25) == (8, 8)

    huge = parse_bbox("430000,4400000,480000,4500000", crs="EPSG:25830")
    with pytest.raises(UsageError):
        estimate_wcs_dimensions(huge, 5)


def test_wcs_get_coverage_tiff_and_400_xml(tmp_path: Path) -> None:
    tiff_bytes = make_tiff(8, 8)
    err_xml = (FIXTURES / "2026-12-17_wcs_exception_4096.xml").read_bytes()

    def handler_ok(request: httpx.Request) -> httpx.Response:
        subsets = request.url.params.get_list("subset")
        assert subsets == ["x(439800.0,440000.0)", "y(4474600.0,4474800.0)"]
        assert request.url.params["coverageId"] == "Elevacion25830_25"
        return httpx.Response(200, headers={"Content-Type": "image/tiff"}, content=tiff_bytes)

    bbox = parse_bbox("439800,4474600,440000,4474800", crs="EPSG:25830")
    with _make_client(handler_ok, tmp_path) as client:
        data, mime, cov, w, h, _ = WcsAdapter(client).get_coverage(
            bbox, product="mdt", resolution=25
        )
    assert data == tiff_bytes
    assert mime == "image/tiff"
    assert cov == "Elevacion25830_25"
    assert (w, h) == (8, 8)

    def handler_400(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, headers={"Content-Type": "text/xml"}, content=err_xml)

    with _make_client(handler_400, tmp_path) as client, pytest.raises(UpstreamError) as exc_info:
        WcsAdapter(client).get_coverage(bbox, product="mdt", resolution=25)
    assert exc_info.value.exit_code == 5
    assert "MAXSIZE=4096" in (exc_info.value.detail or "")


def test_wcs_reads_real_tiff_dimensions(tmp_path: Path) -> None:
    real_tiff = make_tiff(34, 44)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "image/tiff"}, content=real_tiff)

    bbox = parse_bbox("439800,4474600,440000,4474800", crs="EPSG:25830")
    with _make_client(handler, tmp_path) as client:
        _, _, _, w, h, _ = WcsAdapter(client).get_coverage(bbox, product="mdt", resolution=25)
    assert (w, h) == (34, 44)

    def handler_truncated(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "image/tiff"}, content=b"II*\x00")

    with _make_client(handler_truncated, tmp_path) as client, pytest.raises(SchemaChangedError):
        WcsAdapter(client).get_coverage(bbox, product="mdt", resolution=25)
