# SPDX-License-Identifier: MIT
"""Immutable dataclasses for normalized geospatial results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class ElevationPoint:
    """Normalized elevation result for a single coordinate."""

    lat: float
    lon: float
    elevation_m: float | None
    status: Literal["ok", "out_of_coverage"]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict with standard precision."""
        return {
            "lat": round(self.lat, 6),
            "lon": round(self.lon, 6),
            "elevation_m": round(self.elevation_m, 2) if self.elevation_m is not None else None,
            "status": self.status,
        }


@dataclass(frozen=True)
class ElevationStats:
    """Normalized elevation statistics for a bounding box."""

    min_m: float
    max_m: float
    avg_m: float
    std_m: float
    bbox: list[float]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict."""
        return {
            "min_m": round(self.min_m, 2),
            "max_m": round(self.max_m, 2),
            "avg_m": round(self.avg_m, 2),
            "std_m": round(self.std_m, 2),
            "bbox": self.bbox,
        }


@dataclass(frozen=True)
class ProfilePoint:
    """Single sample along an elevation profile."""

    dist_m: float
    lat: float
    lon: float
    elevation_m: float | None
    status: Literal["ok", "out_of_coverage"]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict."""
        return {
            "dist_m": round(self.dist_m, 2),
            "lat": round(self.lat, 6),
            "lon": round(self.lon, 6),
            "elevation_m": round(self.elevation_m, 2) if self.elevation_m is not None else None,
            "status": self.status,
        }


@dataclass(frozen=True)
class AdminUnit:
    """Normalized administrative unit from OGC API Features."""

    id: str
    name: str
    level: str
    national_code: str | None
    country: str | None
    codnut1: str | None
    codnut2: str | None
    codnut3: str | None
    bbox: list[float] | None = None
    geometry: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict, omitting bbox and geometry unless present."""
        out: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "level": self.level,
            "national_code": self.national_code,
            "country": self.country,
            "codnut1": self.codnut1,
            "codnut2": self.codnut2,
            "codnut3": self.codnut3,
        }
        if self.bbox is not None:
            out["bbox"] = self.bbox
        if self.geometry is not None:
            out["geometry"] = self.geometry
        return out

    def to_geojson_feature(self) -> dict[str, Any]:
        """Serialize as a GeoJSON Feature."""
        feat: dict[str, Any] = {
            "type": "Feature",
            "id": self.id,
            "properties": {
                "name": self.name,
                "level": self.level,
                "national_code": self.national_code,
                "country": self.country,
                "codnut1": self.codnut1,
                "codnut2": self.codnut2,
                "codnut3": self.codnut3,
            },
            "geometry": self.geometry,
        }
        if self.bbox is not None:
            feat["bbox"] = self.bbox
        return feat


@dataclass(frozen=True)
class ImageDownloadResult:
    """Metadata for a downloaded WMS/WCS image written to --out."""

    file: str
    bytes: int
    width: int
    height: int
    content_type: str
    layer: str
    bbox: list[float]
    crs: str
    year: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict, omitting year when None."""
        out: dict[str, Any] = {
            "file": self.file,
            "bytes": self.bytes,
            "width": self.width,
            "height": self.height,
            "content_type": self.content_type,
            "layer": self.layer,
            "bbox": self.bbox,
            "crs": self.crs,
        }
        if self.year is not None:
            out["year"] = self.year
        return out


_GEOGRAPHIC_CRS = frozenset({"EPSG:4326", "EPSG:4258", "CRS84"})


@dataclass(frozen=True)
class TransformResult:
    """Normalized coordinate transformation result."""

    x: float
    y: float
    from_crs: str
    to_crs: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict with precision matching target CRS."""
        digits = 6 if self.to_crs in _GEOGRAPHIC_CRS else 3
        return {
            "x": round(self.x, digits),
            "y": round(self.y, digits),
            "from_crs": self.from_crs,
            "to_crs": self.to_crs,
        }


@dataclass(frozen=True)
class ToponymResult:
    """Normalized NGBE toponym from api-features.ign.es/collections/namedplace."""

    id: str
    label: str
    kind: str | None
    ngbe_code: str | None
    lon: float | None
    lat: float | None
    source_dataset: str | None = None
    date: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict."""
        out: dict[str, Any] = {
            "id": self.id,
            "label": self.label,
            "type": self.kind,
            "ngbe_code": self.ngbe_code,
            "lon": round(self.lon, 6) if self.lon is not None else None,
            "lat": round(self.lat, 6) if self.lat is not None else None,
        }
        if self.source_dataset is not None:
            out["source_dataset"] = self.source_dataset
        if self.date is not None:
            out["date"] = self.date
        return out


@dataclass(frozen=True)
class DemDownloadResult:
    """Metadata for a downloaded WCS MDT/MDS raster written to --out."""

    file: str
    bytes: int
    coverage: str
    width: int
    height: int
    format: str
    bbox_25830: list[float]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict."""
        return {
            "file": self.file,
            "bytes": self.bytes,
            "coverage": self.coverage,
            "width": self.width,
            "height": self.height,
            "format": self.format,
            "bbox_25830": self.bbox_25830,
        }


@dataclass(frozen=True)
class QuakeEvent:
    """Normalized earthquake event from IGN sismologia GeoRSS."""

    id: str | None
    time: str
    magnitude: float
    place: str
    lat: float
    lon: float
    url: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-ready dict."""
        out: dict[str, Any] = {
            "time": self.time,
            "magnitude": round(self.magnitude, 1),
            "place": self.place,
            "lat": round(self.lat, 4),
            "lon": round(self.lon, 4),
            "url": self.url,
        }
        if self.id is not None:
            out["id"] = self.id
        return out
