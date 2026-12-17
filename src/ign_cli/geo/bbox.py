# SPDX-License-Identifier: MIT
"""Bounding box and lat/lon parsing and validation."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ign_cli.errors import UsageError
from ign_cli.geo.crs import normalize_crs, wms_130_bbox_order

SPAIN_LON_MIN = -19.0
SPAIN_LON_MAX = 5.0
SPAIN_LAT_MIN = 27.0
SPAIN_LAT_MAX = 44.5

_GEOGRAPHIC_CRS = frozenset({"EPSG:4326", "EPSG:4258", "CRS84"})


def _ensure_finite(value: float, label: str) -> float:
    if not math.isfinite(value):
        raise UsageError(f"Valor no finito para {label}: {value!r}")
    return value


def _in_spain_geographic(lat: float, lon: float) -> bool:
    return SPAIN_LAT_MIN <= lat <= SPAIN_LAT_MAX and SPAIN_LON_MIN <= lon <= SPAIN_LON_MAX


@dataclass(frozen=True)
class BBox:
    """Axis-aligned bounding box stored in (min_x, min_y, max_x, max_y) order."""

    min_x: float
    min_y: float
    max_x: float
    max_y: float
    crs: str = "EPSG:4326"

    def to_wms_130(self) -> str:
        """Format BBOX for WMS 1.3.0 (flips to lat,lon for EPSG:4326/4258)."""
        if wms_130_bbox_order(self.crs) == "latlon":
            return f"{self.min_y},{self.min_x},{self.max_y},{self.max_x}"
        return self.to_ogc_param()

    def to_ogc_param(self) -> str:
        """Format BBOX in standard (min_x,min_y,max_x,max_y) order."""
        return f"{self.min_x},{self.min_y},{self.max_x},{self.max_y}"

    def as_list(self) -> list[float]:
        """Return [min_x, min_y, max_x, max_y]."""
        return [self.min_x, self.min_y, self.max_x, self.max_y]

    def is_within_spain(self) -> bool:
        """Return True if bbox overlaps Spain's geographic envelope (or is projected)."""
        if self.crs not in _GEOGRAPHIC_CRS:
            return True
        return not (
            self.max_x < SPAIN_LON_MIN
            or self.min_x > SPAIN_LON_MAX
            or self.max_y < SPAIN_LAT_MIN
            or self.min_y > SPAIN_LAT_MAX
        )


def parse_bbox(raw: str, crs: str = "EPSG:4326") -> BBox:
    """Parse 'min_x,min_y,max_x,max_y' into a validated BBox."""
    norm_crs = normalize_crs(crs)
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise UsageError(
            f"BBox inválido: {raw!r}",
            hint="Usa 4 valores separados por comas: minlon,minlat,maxlon,maxlat.",
        )
    try:
        vals = [_ensure_finite(float(p), "bbox") for p in parts]
    except ValueError as exc:
        raise UsageError(
            f"BBox con valores no numéricos: {raw!r}",
            hint="Ejemplo válido: -2.50,36.80,-2.42,36.88",
        ) from exc

    min_x, min_y, max_x, max_y = vals
    if min_x >= max_x or min_y >= max_y:
        raise UsageError(
            f"BBox invertido o degenerado: {raw!r}",
            hint="Debe cumplirse min_x < max_x y min_y < max_y.",
        )

    if norm_crs in _GEOGRAPHIC_CRS:
        if not (-180.0 <= min_x <= 180.0 and -180.0 <= max_x <= 180.0):
            raise UsageError(
                f"Longitud fuera de rango [-180, 180] en bbox: {raw!r}",
                hint="El orden es minlon,minlat,maxlon,maxlat.",
            )
        if not (-90.0 <= min_y <= 90.0 and -90.0 <= max_y <= 90.0):
            raise UsageError(
                f"Latitud fuera de rango [-90, 90] en bbox: {raw!r}",
                hint="El orden es minlon,minlat,maxlon,maxlat.",
            )

    return BBox(min_x=min_x, min_y=min_y, max_x=max_x, max_y=max_y, crs=norm_crs)


def validate_lat_lon(lat: float, lon: float) -> list[str]:
    """Validate geographic lat/lon and return non-blocking warnings if outside Spain."""
    _ensure_finite(lat, "lat")
    _ensure_finite(lon, "lon")
    if not (-90.0 <= lat <= 90.0):
        raise UsageError(
            f"Latitud fuera de rango [-90, 90]: {lat}",
            hint="Comprueba si has intercambiado latitud y longitud.",
        )
    if not (-180.0 <= lon <= 180.0):
        raise UsageError(
            f"Longitud fuera de rango [-180, 180]: {lon}",
            hint="La longitud debe estar entre -180 y 180.",
        )

    warnings: list[str] = []
    if not _in_spain_geographic(lat, lon):
        msg = (
            f"Coordenada ({lat}, {lon}) fuera del ámbito habitual de España "
            f"(lat [{SPAIN_LAT_MIN}, {SPAIN_LAT_MAX}], lon [{SPAIN_LON_MIN}, {SPAIN_LON_MAX}])."
        )
        if _in_spain_geographic(lon, lat):
            msg += " ¿Has intercambiado lat y lon?"
        warnings.append(msg)
    return warnings


def parse_lat_lon_pair(raw: str) -> tuple[float, float]:
    """Parse 'LAT,LON' into (lat, lon) and validate coordinate bounds."""
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise UsageError(
            f"Par de coordenadas inválido: {raw!r}",
            hint="Usa el formato LAT,LON (ejemplo: 37.0945,-3.3960).",
        )
    try:
        lat = float(parts[0])
        lon = float(parts[1])
    except ValueError as exc:
        raise UsageError(
            f"Coordenadas no numéricas: {raw!r}",
            hint="Usa el formato LAT,LON (ejemplo: 37.0945,-3.3960).",
        ) from exc
    validate_lat_lon(lat, lon)
    return lat, lon
