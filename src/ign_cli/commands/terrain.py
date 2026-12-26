# SPDX-License-Identifier: MIT
"""Open terrain surface in a local metric frame."""

import math
from pathlib import Path

import click

from ign_cli.adapters.processes import PROCESSES_HOST, ProcessesAdapter
from ign_cli.attribution import default_attribution
from ign_cli.commands._options import common_options
from ign_cli.commands._runtime import emit_dry_run, make_http_client
from ign_cli.config import Config
from ign_cli.errors import NoDataError, UsageError
from ign_cli.geo import parse_bbox
from ign_cli.geo.tracks import meters
from ign_cli.output import build_envelope, emit_success, write_atomic_bytes


def surface(z: list[float], n: int, dx: float, dy: float, stl: bool) -> bytes:
    vertices = [(i % n * dx, i // n * dy, value) for i, value in enumerate(z)]
    lines = ["solid terrain"] if stl else [f"v {x:.6f} {y:.6f} {h:.6f}" for x, y, h in vertices]
    for j in range(n - 1):
        for i in range(n - 1):
            k = j * n + i
            for a, b, c in ((k, k + 1, k + n), (k + 1, k + n + 1, k + n)):
                if not stl:
                    lines.append(f"f {a + 1} {b + 1} {c + 1}")
                    continue
                x, y, h = vertices[a]
                u, v, w = vertices[b]
                r, s, t = vertices[c]
                normal = (
                    (v - y) * (t - h) - (w - h) * (s - y),
                    (w - h) * (r - x) - (u - x) * (t - h),
                    dx * dy,
                )
                length = math.hypot(*normal)
                lines.append("facet normal " + " ".join(str(f / length) for f in normal))
                lines.append("outer loop")
                lines.extend(
                    f"vertex {vx} {vy} {vz}"
                    for vx, vy, vz in (vertices[a], vertices[b], vertices[c])
                )
                lines.extend(["endloop", "endfacet"])
    if stl:
        lines.append("endsolid terrain")
    return ("\n".join(lines) + "\n").encode()


@click.command("terrain")
@click.option("--bbox", required=True)
@click.option(
    "--grid", type=click.IntRange(2, 50), default=10, show_default=True, help="Vértices por lado."
)
@click.option("--out", type=click.Path(path_type=Path, dir_okay=False), required=True)
@click.option("--force", is_flag=True)
@common_options
def terrain_cmd(config: Config, bbox: str, grid: int, out: Path, force: bool) -> None:
    """Genera una superficie abierta OBJ o STL en metros desde una malla WGS84."""
    if config.crs not in ("EPSG:4326", "CRS84") or out.suffix.lower() not in (".obj", ".stl"):
        raise UsageError("Usa WGS84 y un destino .obj o .stl.")
    if not config.dry_run and out.exists() and not force:
        raise UsageError("El destino ya existe.")
    box = parse_bbox(bbox)
    west, south, east, north = box.as_list()
    if not box.is_within_spain() or max(east - west, north - south) > 1:
        raise UsageError("Usa una zona de España de hasta un grado por lado.")
    mid = (south + north) / 2
    dx = meters((mid, west), (mid, east)) / (grid - 1)
    dy = meters((south, west), (north, west)) / (grid - 1)
    if min(dx, dy) < 1:
        raise UsageError("Separa los vértices al menos un metro.")
    coords = [
        (south + j * (north - south) / (grid - 1), west + i * (east - west) / (grid - 1))
        for j in range(grid)
        for i in range(grid)
    ]
    if config.dry_run:
        url, body = ProcessesAdapter.build_elevation_payload(coords[:100])
        emit_dry_run(
            "terrain",
            method="POST",
            url=url,
            json_body=body,
            source=PROCESSES_HOST,
            attribution=default_attribution(),
            config=config,
            extra=dict(total_points=len(coords), requests=math.ceil(len(coords) / 100)),
        )
        return
    with make_http_client(config) as client:
        heights, resp = ProcessesAdapter(client).get_elevation(coords)
    z = [h.elevation_m for h in heights if h.elevation_m is not None]
    if len(z) != len(coords):
        raise NoDataError("Cobertura incompleta. Reduce o desplaza la zona.")
    mesh = surface(z, grid, dx, dy, out.suffix.lower() == ".stl")
    size = write_atomic_bytes(out, mesh, force=force)
    row = dict(
        file=str(out),
        bytes=size,
        vertices=len(z),
        triangles=2 * (grid - 1) ** 2,
        origin_lon_lat=[west, south],
        spacing_m=[dx, dy],
        axes=["east_m", "north_m", "elevation_m"],
    )
    emit_success(
        build_envelope(
            "terrain",
            [row],
            source=PROCESSES_HOST,
            attribution=default_attribution(),
            elapsed_ms=resp.elapsed_ms,
            cached=resp.cached,
            retrieved_at=resp.retrieved_at or None,
            request=resp.provenance_dict() if config.provenance else None,
        ),
        config.format,
    )
