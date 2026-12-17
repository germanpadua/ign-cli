# SPDX-License-Identifier: MIT
"""CRS normalization and WMS 1.3.0 axis-order helpers."""

from __future__ import annotations

from typing import Literal

from ign_cli.errors import UsageError

_LATLON_CRS = frozenset({"EPSG:4326", "EPSG:4258"})


def normalize_crs(value: str | int) -> str:
    """Normalize a CRS identifier (e.g. 4326, 'epsg:25830', 'CRS84')."""
    if isinstance(value, bool):
        raise UsageError(
            f"CRS inválido: {value!r}",
            hint="Usa EPSG:4326, EPSG:25830 o CRS84.",
        )
    if isinstance(value, int):
        if value <= 0:
            raise UsageError(
                f"Código EPSG inválido: {value}",
                hint="Usa un entero positivo como 4326 o 25830.",
            )
        return f"EPSG:{value}"

    raw = value.strip().upper()
    if not raw:
        raise UsageError("El CRS no puede estar vacío.", hint="Usa EPSG:4326 o EPSG:25830.")
    if raw in ("CRS84", "OGC:CRS84", "WGS84"):
        return "EPSG:4326" if raw == "WGS84" else "CRS84"
    if raw.isdigit():
        code = int(raw)
        if code <= 0:
            raise UsageError(f"Código EPSG inválido: {value!r}")
        return f"EPSG:{code}"
    if raw.startswith("EPSG:"):
        suffix = raw.removeprefix("EPSG:")
        if suffix.isdigit() and int(suffix) > 0:
            return f"EPSG:{int(suffix)}"
    raise UsageError(
        f"CRS no reconocido: {value!r}",
        hint="Usa EPSG:4326, EPSG:25830 o CRS84.",
    )


def crs_epsg_code(crs: str) -> int:
    """Extract the integer EPSG code from a normalized CRS string."""
    normalized = normalize_crs(crs)
    if normalized == "CRS84":
        return 4326
    if not normalized.startswith("EPSG:"):
        raise UsageError(
            f"El CRS {normalized!r} no tiene código EPSG numérico.",
            hint="Usa un CRS como EPSG:4326 o EPSG:25830.",
        )
    return int(normalized.removeprefix("EPSG:"))


def wms_130_bbox_order(crs: str) -> Literal["latlon", "lonlat"]:
    """Return axis order expected by WMS 1.3.0 BBOX for the given CRS."""
    normalized = normalize_crs(crs)
    if normalized in _LATLON_CRS:
        return "latlon"
    return "lonlat"
