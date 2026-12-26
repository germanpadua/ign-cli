# SPDX-License-Identifier: MIT
"""Verified per-provider catalogues, stored separately from HTTP cache entries."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ign_cli.adapters.imagery import PROVIDERS
from ign_cli.adapters.maps import extent_status
from ign_cli.cache import TTL_CAPABILITIES
from ign_cli.config import Config
from ign_cli.geo import BBox
from ign_cli.output import write_atomic_bytes

Row = dict[str, Any]


def path_for(config: Config, key: str) -> Path:
    return config.cache_dir / "providers" / f"{key}.json"


def describe(key: str) -> Row:
    service = PROVIDERS[key]
    return dict(
        provider=key,
        url=service.url,
        attribution=service.credit,
        default_layer=service.default_layer,
        verified=service.verified,
        catalog="local" if service.series else "wms",
        **({"years": [int(y) for y in service.series]} if service.series else {}),
    )


def snapshot(config: Config, key: str, *, expired: bool = False) -> Row | None:
    if config.no_cache:
        return None
    provider = PROVIDERS[key]
    try:
        data = json.loads(path_for(config, key).read_bytes())
        if (
            not isinstance(data, dict)
            or data["provider"] != key
            or data["url"] != provider.url
            or data["version"] != 1
        ):
            return None
        if not expired and not 0 <= time.time() - data["saved_at"] < TTL_CAPABILITIES:
            return None
        rows = data["layers"]
        if not isinstance(rows, list) or not rows or not isinstance(data["retrieved_at"], str):
            return None
        seen = set()
        for row in rows:
            name = row["layer"]
            if (
                not isinstance(name, str)
                or not name
                or name in seen
                or not isinstance(row.get("title", ""), str)
            ):
                return None
            if "year" in row and type(row["year"]) is not int:
                return None
            seen.add(name)
            if provider.series:
                url, wms_layer, _ = provider.series[name]
                if (
                    row["url"] != url
                    or row["wms_layer"] != wms_layer
                    or row.get("year") != int(name)
                    or "extent" not in row
                ):
                    return None
            elif (
                row["url"] != provider.url
                or "," in name
                or (provider.prefixes and not name.lower().startswith(provider.prefixes))
            ):
                return None
            if "extent" in row:
                w, s, e, n = row["extent"]
                if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
                    return None
        if provider.default_layer and provider.default_layer not in seen:
            return None
        if provider.series and seen != set(provider.series):
            return None
        return data
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return None


def store_snapshot(config: Config, key: str, rows: list[Row], date: str) -> None:
    payload = dict(
        version=1,
        provider=key,
        url=PROVIDERS[key].url,
        saved_at=time.time(),
        retrieved_at=date,
        layers=rows,
    )
    write_atomic_bytes(
        path_for(config, key),
        json.dumps(payload, ensure_ascii=False, allow_nan=False).encode(),
        force=True,
    )


def layers_for(data: Row, area: BBox | None) -> list[Row]:
    rows = []
    for layer in data["layers"]:
        row = dict(layer)
        if area:
            row["coverage"] = extent_status(area, *row["extent"]) if "extent" in row else "unknown"
        rows.append(row)
    return rows
