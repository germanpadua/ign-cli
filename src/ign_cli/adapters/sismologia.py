# SPDX-License-Identifier: MIT
"""Adapter for IGN recent earthquakes GeoRSS feed."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from ign_cli.cache import TTL_QUAKES
from ign_cli.errors import SchemaChangedError
from ign_cli.http import HttpClient, HttpResponse
from ign_cli.models import QuakeEvent

SISMOLOGIA_HOST = "www.ign.es"
SISMOLOGIA_RSS_URL = f"https://{SISMOLOGIA_HOST}/ign/RssTools/sismologia.xml"

_DESC_RE = re.compile(
    r"magnitud\s+([0-9]+(?:\.[0-9]+)?)\s+en\s+(.+?)\s+en\s+la\s+fecha\s+"
    r"(\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2}:\d{2})"
)
_TITLE_DATE_RE = re.compile(r"(\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2}:\d{2})")
_COORD_TAIL_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def _child_text(item: ET.Element, local_name: str) -> str | None:
    for child in item:
        if child.tag.rsplit("}", 1)[-1] == local_name and child.text:
            text = child.text.strip()
            if text:
                return text
    return None


def _parse_es_datetime(raw: str) -> datetime:
    dt = datetime.strptime(raw.strip(), "%d/%m/%Y %H:%M:%S")
    return dt.replace(tzinfo=UTC)


def _extract_evid(url: str) -> str | None:
    if not url:
        return None
    qs = parse_qs(urlparse(url).query)
    vals = qs.get("evid")
    if vals and vals[0]:
        return vals[0]
    return None


class SismologiaAdapter:
    """Client adapter for IGN GeoRSS sismologia.xml (last 10 days)."""

    def __init__(self, client: HttpClient) -> None:
        self.client = client

    def get_recent_quakes(
        self,
        *,
        min_mag: float | None = None,
        limit: int | None = None,
        last_days: int | None = None,
        now: datetime | None = None,
    ) -> tuple[list[QuakeEvent], HttpResponse]:
        """Fetch recent earthquakes from GeoRSS and apply client-side filters."""
        root, resp = self.client.get_xml(SISMOLOGIA_RSS_URL, cache_ttl_s=TTL_QUAKES)
        if root.tag.rsplit("}", 1)[-1].lower() != "rss":
            raise SchemaChangedError(
                "El feed de sismología no tiene raíz RSS válida.",
                detail=f"Raíz XML: {root.tag}",
                upstream={"http_status": resp.status_code, "url": resp.url},
            )

        cutoff: datetime | None = None
        if last_days is not None:
            ref_now = now if now is not None else datetime.now(UTC)
            cutoff = ref_now - timedelta(days=last_days)

        events: list[QuakeEvent] = []
        for elem in root.iter():
            if elem.tag.rsplit("}", 1)[-1] != "item":
                continue

            title = _child_text(elem, "title") or ""
            link = _child_text(elem, "link") or _child_text(elem, "guid") or ""
            desc = _child_text(elem, "description") or ""

            match = _DESC_RE.search(desc)
            if not match:
                continue
            magnitude = float(match.group(1))
            place = match.group(2).strip()
            dt_str = match.group(3)
            if not dt_str:
                tmatch = _TITLE_DATE_RE.search(title)
                if not tmatch:
                    continue
                dt_str = tmatch.group(1)

            event_dt = _parse_es_datetime(dt_str)
            if cutoff is not None and event_dt < cutoff:
                continue
            if min_mag is not None and magnitude < min_mag:
                continue

            lat_txt = _child_text(elem, "lat")
            lon_txt = _child_text(elem, "long")
            if lat_txt is not None and lon_txt is not None:
                lat = float(lat_txt)
                lon = float(lon_txt)
            else:
                georss_pt = _child_text(elem, "point")
                if georss_pt:
                    parts = georss_pt.split()
                    if len(parts) < 2:
                        continue
                    lat, lon = float(parts[0]), float(parts[1])
                else:
                    cmatch = _COORD_TAIL_RE.search(desc)
                    if not cmatch:
                        continue
                    lat, lon = float(cmatch.group(1)), float(cmatch.group(2))

            events.append(
                QuakeEvent(
                    id=_extract_evid(link),
                    time=event_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    magnitude=magnitude,
                    place=place,
                    lat=lat,
                    lon=lon,
                    url=link,
                )
            )
            if limit is not None and len(events) >= limit:
                break

        return events, resp
