# SPDX-License-Identifier: MIT
"""Adapter for IGN recent earthquakes GeoRSS feed."""

from __future__ import annotations

import math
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
    r"magnitud\s+([+-]?[0-9]+(?:\.[0-9]+)?)\s+en\s+(.+?)\s+en\s+la\s+fecha\s+"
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
    try:
        dt = datetime.strptime(raw.strip(), "%d/%m/%Y %H:%M:%S")
    except ValueError as exc:
        raise SchemaChangedError(
            "Fecha inválida en el feed de sismología.",
            detail=f"fecha={raw!r}",
        ) from exc
    return dt.replace(tzinfo=UTC)


def _parse_float(raw: str, label: str) -> float:
    try:
        val = float(raw.strip())
    except ValueError as exc:
        raise SchemaChangedError(
            f"Valor numérico inválido para {label} en el feed de sismología.",
            detail=f"{label}={raw!r}",
        ) from exc
    if not math.isfinite(val):
        raise SchemaChangedError(
            f"Valor no finito para {label} en el feed de sismología.",
            detail=f"{label}={raw!r}",
        )
    return val


def _extract_evid(url: str) -> str | None:
    if not url:
        return None
    qs = parse_qs(urlparse(url).query)
    vals = qs.get("evid")
    if vals and vals[0]:
        return vals[0]
    return None


def _parse_item(elem: ET.Element, url: str, status: int) -> tuple[datetime, QuakeEvent]:
    title = _child_text(elem, "title") or ""
    link = _child_text(elem, "link") or _child_text(elem, "guid") or ""
    desc = _child_text(elem, "description") or ""

    match = _DESC_RE.search(desc)
    if not match:
        raise SchemaChangedError(
            "Elemento <item> del feed sísmico con formato de descripción no reconocido.",
            detail=f"description={desc[:120]!r}",
            upstream={"http_status": status, "url": url},
        )
    magnitude = _parse_float(match.group(1), "magnitude")
    place = match.group(2).strip()
    dt_str = match.group(3)
    if not dt_str:
        tmatch = _TITLE_DATE_RE.search(title)
        if not tmatch:
            raise SchemaChangedError(
                "Elemento <item> del feed sísmico sin fecha reconocible.",
                upstream={"http_status": status, "url": url},
            )
        dt_str = tmatch.group(1)

    event_dt = _parse_es_datetime(dt_str)

    lat_txt = _child_text(elem, "lat")
    lon_txt = _child_text(elem, "long")
    if lat_txt is not None and lon_txt is not None:
        lat = _parse_float(lat_txt, "geo:lat")
        lon = _parse_float(lon_txt, "geo:long")
    else:
        georss_pt = _child_text(elem, "point")
        if georss_pt:
            parts = georss_pt.split()
            if len(parts) < 2:
                raise SchemaChangedError(
                    "Coordenada georss:point incompleta en el feed de sismología.",
                    detail=f"point={georss_pt!r}",
                )
            lat = _parse_float(parts[0], "georss:point.lat")
            lon = _parse_float(parts[1], "georss:point.lon")
        else:
            cmatch = _COORD_TAIL_RE.search(desc)
            if not cmatch:
                raise SchemaChangedError(
                    "Elemento <item> del feed sísmico sin coordenadas.",
                    upstream={"http_status": status, "url": url},
                )
            lat = _parse_float(cmatch.group(1), "description.lat")
            lon = _parse_float(cmatch.group(2), "description.lon")

    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise SchemaChangedError(
            "Coordenadas fuera de rango en el feed de sismología.",
            detail=f"lat={lat}, lon={lon}",
        )

    return event_dt, QuakeEvent(
        id=_extract_evid(link),
        time=event_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        magnitude=magnitude,
        place=place,
        lat=lat,
        lon=lon,
        url=link,
    )


class SismologiaAdapter:
    """Client adapter for IGN GeoRSS sismologia.xml (last 10 days, UTC)."""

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
        """Fetch recent earthquakes from GeoRSS, validating every item before filtering."""
        root, resp = self.client.get_xml(SISMOLOGIA_RSS_URL, cache_ttl_s=TTL_QUAKES)
        try:
            if root.tag.rsplit("}", 1)[-1].lower() != "rss":
                raise SchemaChangedError(
                    "El feed de sismología no tiene raíz RSS válida.",
                    detail=f"Raíz XML: {root.tag}",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )

            channel = next(
                (child for child in root if child.tag.rsplit("}", 1)[-1] == "channel"),
                None,
            )
            if channel is None:
                raise SchemaChangedError(
                    "El feed RSS de sismología no contiene elemento <channel>.",
                    upstream={"http_status": resp.status_code, "url": resp.url},
                )

            items = [child for child in channel if child.tag.rsplit("}", 1)[-1] == "item"]
            parsed = [_parse_item(elem, resp.url, resp.status_code) for elem in items]
        except SchemaChangedError:
            self.client.invalidate_cache(resp)
            raise

        cutoff: datetime | None = None
        if last_days is not None:
            ref_now = now if now is not None else datetime.now(UTC)
            cutoff = ref_now - timedelta(days=last_days)

        events: list[QuakeEvent] = []
        for event_dt, event in parsed:
            if cutoff is not None and event_dt < cutoff:
                continue
            if min_mag is not None and event.magnitude < min_mag:
                continue
            events.append(event)
            if limit is not None and len(events) >= limit:
                break

        return events, resp
