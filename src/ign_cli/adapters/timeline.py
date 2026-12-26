# SPDX-License-Identifier: MIT
"""Find imagery for one WGS84 area, retaining each provider's layer identifiers."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from typing import Any

from ign_cli.adapters.imagery import LAST_YEAR, PROVIDERS, REGIONS
from ign_cli.adapters.maps import MapsAdapter, extent_status
from ign_cli.adapters.providers import layers_for, snapshot
from ign_cli.errors import IgnCliError, NoDataError, UsageError
from ign_cli.geo import BBox, parse_bbox, validate_lat_lon
from ign_cli.http import HttpClient, HttpResponse
from ign_cli.images import blank_status

YEAR = re.compile(
    r"(?<!\d)((?:18|19|20)\d{2})(?!\d)(?:\s*[-–/]\s*((?:19|20)?\d{2})(?!\d|\s*(?:cm|mm|m\b)))?",
    re.I,
)


def interval(provider: str, row: dict[str, Any]) -> tuple[int | None, int | None]:
    if "year" in row:
        y = int(row["year"])
        return y, LAST_YEAR.get(provider, {}).get(y, y)
    for value in (row.get("title", ""), row["layer"]):
        if provider == "euskadi":
            value = re.sub(r"(\d{4})_(\d{2})(?!\d)", r"\1-\2", value)
        elif provider == "navarra":
            value = re.sub(r"^ortofoto_\d+_", "", value)
        match = YEAR.search(value)
        if not match:
            continue
        first = int(match[1])
        last = first
        if match[2]:
            last = int(match[2])
            if last < 100:
                last += first // 100 * 100
                if last < first:
                    last += 100
            if last > first + 30 or last < first:
                last = first
        return first, last
    return None, None


def metadata(provider: str, row: dict[str, Any]) -> dict[str, Any]:
    """Retain explicit catalogue hints without inferring precision from WMS scale."""
    text = f"{row.get('title', '')} {row['layer']} {row.get('wms_layer', '')}".lower()
    resolution = re.search(r"(?<![\d.])(\d{1,3}(?:[.,]\d+)?)\s*cm(?![a-z])", text)
    infrared = bool(re.search(r"\birg?\b", text)) or any(
        marker in text for marker in ("infr", "_irc", "-irc", "_irrg", "-ir-", "_cir_")
    )
    band = "infrared" if infrared else None
    if not band and any(marker in text for marker in ("color", "rgb", "colour")):
        band = "color"
    if not band and any(marker in text for marker in ("blanc", "pancrom", "-bn-", "_pan")):
        band = "monochrome"
    return dict(
        resolution_cm=float(resolution[1].replace(",", ".")) if resolution else None,
        band=band,
        pnoa_mentioned="pnoa" in text,
    )


def around(lat: float, lon: float, radius: int) -> BBox:
    if validate_lat_lon(lat, lon):
        raise UsageError("El centro está fuera del ámbito de España.")
    dy = math.degrees(radius / 6371008.8)
    dx = dy / math.cos(math.radians(lat))
    return parse_bbox(f"{lon - dx:.8f},{lat - dy:.8f},{lon + dx:.8f},{lat + dy:.8f}")


def regional_providers(info: dict[str, Any]) -> tuple[str, ...]:
    code = str(info.get("comunidadAutonomaCode", "")).zfill(2)
    extra = ("madrid-ciudad",) if str(info.get("muniCode")) == "28079" else ()
    return ("pnoa", *REGIONS.get(code, ()), *extra)


def local_layers(provider: str, area: BBox | None) -> list[dict[str, Any]]:
    rows = []
    for year, (url, layer, extent) in PROVIDERS[provider].series.items():
        row: dict[str, Any] = dict(year=int(year), layer=year, wms_layer=layer, url=url)
        if area:
            row["coverage"] = extent_status(area, *extent)
        rows.append(row)
    return rows


@dataclass
class Survey:
    client: HttpClient
    responses: list[HttpResponse] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    blocked: set[str] = field(default_factory=set)
    calls: int = 0
    snapshots: dict[str, str] = field(default_factory=dict)
    image_errors: list[IgnCliError] = field(default_factory=list)

    def before_request(self) -> None:
        if self.calls and self.client.config.pause_s:
            self.client._sleep(self.client.config.pause_s)
        self.calls += 1

    def layers(self, provider: str, area: BBox) -> list[dict[str, Any]]:
        source = PROVIDERS[provider]
        saved = snapshot(self.client.config, provider)
        if saved:
            self.snapshots[provider] = saved["retrieved_at"]
            return layers_for(saved, area)
        if source.series:
            return local_layers(provider, area)
        self.before_request()
        rows, resp = MapsAdapter(self.client).list_historic_layers(
            source.url, source.prefixes, area
        )
        self.responses.append(resp)
        return rows

    def discover(
        self, providers: tuple[str, ...], area: BBox, start: int | None, end: int | None
    ) -> list[dict[str, Any]]:
        rows = []
        failures = []
        for key in providers:
            try:
                layers = self.layers(key, area)
            except IgnCliError as exc:
                failures.append(exc)
                self.warnings.append(f"{key}: {exc.code}. Catálogo incompleto.")
                continue
            for item in layers:
                if item["coverage"] == "outside":
                    continue
                first, last = interval(key, item)
                if (
                    start
                    and (last is None or last < start)
                    or end
                    and (first is None or first > end)
                ):
                    continue
                rows.append(
                    dict(
                        provider=key,
                        layer=item["layer"],
                        title=item.get("title", item["layer"]),
                        year=first,
                        end_year=last,
                        coverage=item["coverage"],
                        attribution=PROVIDERS[key].credit,
                        **metadata(key, item),
                    )
                )
        if not rows:
            if failures:
                raise failures[0]
            raise NoDataError("No hay capas para esa zona e intervalo.")
        return sorted(rows, key=lambda row: (row["year"] or 9999, row["provider"], row["layer"]))

    def image(self, row: dict[str, Any], area: BBox, width: int, height: int) -> bytes | None:
        key = row["provider"]
        source = PROVIDERS[key]
        if source.host in self.blocked:
            row["skip_reason"] = "provider_blocked"
            return None
        box = replace(area, crs="CRS84") if key == "madrid-ciudad" else area
        self.before_request()
        try:
            data, mime, _, resp = MapsAdapter(self.client).get_ortho(
                box,
                target=source.resolve(row["layer"]),
                width=width,
                height=height,
                img_format="png",
                allow_blank=True,
            )
        except IgnCliError as exc:
            self.image_errors.append(exc)
            self.warnings.append(f"{key} / {row['layer']}: {exc.code}")
            if int(exc.exit_code) in (4, 6):
                self.blocked.add(source.host)
            row.update(sample="error", coverage="unknown")
            return None
        self.responses.append(resp)
        blank = blank_status(data, mime)
        row.update(
            sample={True: "uniform", False: "image", None: "unchecked"}[blank],
            coverage="sampled" if blank is False else "unknown",
        )
        return data if blank is False else None
