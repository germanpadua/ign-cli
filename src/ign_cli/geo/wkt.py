# SPDX-License-Identifier: MIT
"""WKT geometry builders tailored to api-processes.idee.es rules."""

from __future__ import annotations

import math
from collections.abc import Sequence

from ign_cli.errors import UsageError


def _check_point(lon: float, lat: float) -> tuple[float, float]:
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise UsageError(f"Coordenada no finita en WKT: ({lon!r}, {lat!r})")
    return lon, lat


def point_wkt(lon: float, lat: float) -> str:
    """Build WKT POINT(lon lat)."""
    x, y = _check_point(lon, lat)
    return f"POINT({x} {y})"


def multipoint_wkt(points: Sequence[tuple[float, float]]) -> str:
    """Build WKT MULTIPOINT(lon lat, lon lat) with mandatory comma+space separator."""
    if not points:
        raise UsageError("MULTIPOINT requiere al menos un punto.")
    coords = [_check_point(lon, lat) for lon, lat in points]
    joined = ", ".join(f"{x} {y}" for x, y in coords)
    return f"MULTIPOINT({joined})"
