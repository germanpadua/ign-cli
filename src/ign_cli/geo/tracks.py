# SPDX-License-Identifier: MIT
"""WGS84 route input and piecewise sampling."""

import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from ign_cli.errors import UsageError
from ign_cli.geo import validate_lat_lon

Point = tuple[float, float]


def read_track(path: Path) -> list[Point]:
    try:
        if path.stat().st_size > 8_000_000:
            raise UsageError("La ruta supera 8 MB.")
        text = path.read_text(encoding="utf-8-sig")
        if text.lstrip().startswith("<"):
            if "<!DOCTYPE" in text:
                raise UsageError("GPX con DTD no admitido.")
            root = ET.fromstring(text)
            segments = root.findall("./{*}trk/{*}trkseg") + root.findall("./{*}rte")
            if root.tag.split("}")[-1] != "gpx" or len(segments) != 1:
                raise UsageError("Usa un GPX con una ruta o un único segmento continuo.")
            points = [
                (float(p.attrib["lat"]), float(p.attrib["lon"]))
                for p in segments[0]
                if p.tag.split("}")[-1] in ("trkpt", "rtept")
            ]
        else:
            data = json.loads(text)
            if isinstance(data, dict) and data.get("type") == "Feature":
                data = data.get("geometry")
            if not isinstance(data, dict) or data.get("type") != "LineString":
                raise UsageError("Usa LineString o Feature de tipo LineString.")
            points = []
            for pair in data["coordinates"]:
                if (
                    not isinstance(pair, list)
                    or len(pair) < 2
                    or any(type(v) not in (int, float) for v in pair[:2])
                ):
                    raise UsageError("Coordenadas de ruta inválidas.")
                points.append((float(pair[1]), float(pair[0])))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
        ET.ParseError,
    ) as exc:
        raise UsageError("No se pudo interpretar la ruta.") from exc
    for point in points:
        validate_lat_lon(*point)
    return points


def meters(a: Point, b: Point) -> float:
    lat, lon = map(math.radians, a)
    y, x = map(math.radians, b)
    h = math.sin((y - lat) / 2) ** 2 + math.cos(lat) * math.cos(y) * math.sin((x - lon) / 2) ** 2
    return 12742017.6 * math.asin(math.sqrt(min(1, h)))


def sample(points: list[Point], step: int) -> tuple[list[Point], list[float]]:
    if len(points) < 2:
        raise UsageError("Indica dos o más vértices.")
    samples = [points[0]]
    distances = [0.0]
    for a, b in zip(points, points[1:], strict=False):
        length = meters(a, b)
        if length < 0.001:
            continue
        count = math.ceil(length / step)
        if len(samples) + count > 5000 or abs(a[1] - b[1]) > 180:
            raise UsageError("Ruta demasiado extensa. Reduce vértices o aumenta --distance.")
        for i in range(1, count + 1):
            samples.append((a[0] + (b[0] - a[0]) * i / count, a[1] + (b[1] - a[1]) * i / count))
            distances.append(distances[-1] + length / count)
    if len(samples) < 2:
        raise UsageError("Ruta sin longitud.")
    return samples, distances
