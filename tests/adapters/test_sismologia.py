# SPDX-License-Identifier: MIT
"""Offline contract tests for SismologiaAdapter against trimmed real GeoRSS fixture."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from ign_cli.adapters.sismologia import SismologiaAdapter
from ign_cli.cache import DiskCache
from ign_cli.config import Config
from ign_cli.errors import SchemaChangedError
from ign_cli.http import HttpClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _make_client(handler: object, tmp_path: Path) -> HttpClient:
    cfg = Config(no_cache=True, cache_dir=tmp_path, retries=1)
    cache = DiskCache(tmp_path, enabled=False)
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return HttpClient(cfg, cache=cache, transport=transport, sleep_fn=lambda _: None)


def test_get_recent_quakes_filters(tmp_path: Path) -> None:
    rss_xml = (FIXTURES / "2026-12-17_sismologia_georss.xml").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "application/xml"}, content=rss_xml)

    ref_now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
    with _make_client(handler, tmp_path) as client:
        adapter = SismologiaAdapter(client)
        all_events, _ = adapter.get_recent_quakes(now=ref_now)
        assert len(all_events) == 3
        assert all_events[0].id == "es2026yqbbc"
        assert all_events[0].magnitude == 3.6
        assert all_events[0].place == "GOLFO DE CÁDIZ"
        assert all_events[0].time == "2026-12-17T05:45:36Z"

        mag3, _ = adapter.get_recent_quakes(min_mag=3.0, now=ref_now)
        assert len(mag3) == 1

        last_2d, _ = adapter.get_recent_quakes(last_days=2, now=ref_now)
        assert len(last_2d) == 2

        limited, _ = adapter.get_recent_quakes(limit=1, now=ref_now)
        assert len(limited) == 1


def test_get_recent_quakes_rejects_non_rss_xml(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "text/xml"},
            content=b"<html><body>Not RSS</body></html>",
        )

    with _make_client(handler, tmp_path) as client, pytest.raises(SchemaChangedError):
        SismologiaAdapter(client).get_recent_quakes()


def test_get_recent_quakes_malformed_date_and_coord_raise_schema_changed(tmp_path: Path) -> None:
    bad_date_xml = (
        b"<?xml version='1.0' encoding='UTF-8'?>"
        b"<rss><channel><item>"
        b"<description>terremoto de magnitud 3.0 en TEST "
        b"en la fecha 99/99/2026 5:45:36</description>"
        b"<geo:lat xmlns:geo='http://www.w3.org/2003/01/geo/wgs84_pos#'>36.6</geo:lat>"
        b"<geo:long xmlns:geo='http://www.w3.org/2003/01/geo/wgs84_pos#'>-7.3</geo:long>"
        b"</item></channel></rss>"
    )

    def handler_bad_date(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, headers={"Content-Type": "application/xml"}, content=bad_date_xml
        )

    with _make_client(handler_bad_date, tmp_path) as client, pytest.raises(SchemaChangedError):
        SismologiaAdapter(client).get_recent_quakes()

    bad_coord_xml = (
        b"<?xml version='1.0' encoding='UTF-8'?>"
        b"<rss><channel><item>"
        b"<description>terremoto de magnitud 3.0 en TEST "
        b"en la fecha 17/12/2026 5:45:36</description>"
        b"<geo:lat xmlns:geo='http://www.w3.org/2003/01/geo/wgs84_pos#'>abc</geo:lat>"
        b"<geo:long xmlns:geo='http://www.w3.org/2003/01/geo/wgs84_pos#'>-7.3</geo:long>"
        b"</item></channel></rss>"
    )

    def handler_bad_coord(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, headers={"Content-Type": "application/xml"}, content=bad_coord_xml
        )

    with _make_client(handler_bad_coord, tmp_path) as client, pytest.raises(SchemaChangedError):
        SismologiaAdapter(client).get_recent_quakes()
