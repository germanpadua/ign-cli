# SPDX-License-Identifier: MIT
"""Select and stream checked WMS images into a standalone, offline viewer."""

import base64
import json
import statistics
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ign_cli.adapters.timeline import Survey
from ign_cli.errors import NoDataError, SchemaChangedError, UsageError
from ign_cli.geo import BBox
from ign_cli.images import atlas_pixels
from ign_cli.output import write_atomic_chunks

Row = dict[str, Any]


def _html(
    label: str,
    frames: list[Row],
    width: int,
    height: int,
    area: BBox,
    assets: dict[str, Path],
    skipped: list[Row],
) -> Iterator[bytes]:
    template = files("ign_cli").joinpath("atlas.html").read_text(encoding="utf-8")
    before, after = template.split("__ATLAS_IMAGES__")
    yield before.encode()
    for key, path in assets.items():
        yield f'<script type="application/octet-stream" id="{key}">data:image/png;base64,'.encode()
        yield base64.b64encode(path.read_bytes())
        yield b"</script>\n"
    payload = dict(
        label=label,
        width=width,
        height=height,
        bounds=area.as_list(),
        frames=frames,
        skipped=skipped,
    )
    safe = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )
    yield after.replace("__ATLAS_DATA__", safe).encode()


def _rank(row: Row) -> tuple[Any, ...]:
    return (
        row["year"] or 9999,
        row.get("background_pct", 0) > 25,
        row.get("band") == "infrared",
        row.get("resolution_cm") or float("inf"),
        row.get("background_pct", 0),
        row["provider"],
        row["layer"],
    )


def _select(rows: list[Row]) -> tuple[list[Row], list[Row]]:
    """Only collapse pixel-identical views within the same year, retaining their credits."""
    frames: list[Row] = []
    seen: dict[tuple[int | None, str], Row] = {}
    years: set[int] = set()
    for row in sorted(rows, key=_rank):
        if "asset" not in row:
            continue
        year = row["year"]
        key = year, row["asset"]
        if key in seen:
            first = seen[key]
            row["skip_reason"] = "duplicate"
            row["duplicate_of"] = dict(provider=first["provider"], layer=first["layer"])
            first.setdefault("duplicates", []).append(
                {k: row[k] for k in ("provider", "layer", "attribution", "title")}
            )
            continue
        seen[key] = row
        row["preferred"] = year is not None and year not in years
        if year is not None:
            years.add(year)
        frames.append(row)
    skipped = [
        dict(
            provider=r["provider"],
            layer=r["layer"],
            year=r["year"],
            reason=r.get("skip_reason", r.get("sample", "skipped")),
            **({"duplicate_of": r["duplicate_of"]} if "duplicate_of" in r else {}),
        )
        for r in rows
        if "asset" not in r or "skip_reason" in r
    ]
    return frames, skipped


def _flag_similar(frames: list[Row], grids: dict[str, list[float]]) -> None:
    """Expose visual similarity as a hint only, without removing different images."""
    previous: dict[int, list[Row]] = {}
    for frame in frames:
        year = frame["year"]
        if year is None or frame["background_pct"] > 25 or frame["band"] == "infrared":
            continue
        grid = grids[frame["asset"]]
        if max(grid) - min(grid) < 10:
            continue
        candidates = previous.setdefault(year, [])
        scores = [
            (statistics.correlation(grid, grids[other["asset"]]), other)
            for other in candidates
            if other["provider"] != frame["provider"]
        ]
        if scores:
            score, match = max(scores, key=lambda pair: pair[0])
            if score >= 0.97:
                frame["similar_to"] = dict(
                    provider=match["provider"], layer=match["layer"], correlation=round(score, 4)
                )
        candidates.append(frame)


def publish(
    survey: Survey,
    selected: list[Row],
    area: BBox,
    width: int,
    height: int,
    label: str,
    out: Path,
    force: bool,
    all_years: bool,
) -> Row:
    assets: dict[str, Path] = {}
    grids: dict[str, list[float]] = {}
    try:
        with TemporaryDirectory(prefix="ign-atlas-") as directory:
            for index, row in enumerate(selected):
                if row["provider"] == "canarias":
                    row["skip_reason"] = "restricted"
                    continue
                count = len(survey.responses)
                data = survey.image(row, area, width, height)
                if len(survey.responses) > count:
                    survey.responses[-1] = survey.responses[-1].without_body()
                if not data:
                    continue
                if all_years:
                    try:
                        key, background, grid = atlas_pixels(data)
                    except SchemaChangedError as exc:
                        row["skip_reason"] = "unchecked"
                        survey.image_errors.append(exc)
                        continue
                    if background == 1:
                        row["skip_reason"] = "near_white"
                        continue
                    grids["png-" + key] = grid
                    row["background_pct"] = round(100 * background, 2)
                else:
                    key = str(index)
                asset = "png-" + key
                if asset not in assets:
                    path = Path(directory) / asset
                    path.write_bytes(data)
                    assets[asset] = path
                row["asset"] = asset
            frames, skipped = _select(selected)
            if all_years:
                _flag_similar(frames, grids)
            if skipped:
                survey.warnings.append(
                    f"{len(skipped)} capas omitidas. Consulta results[0].skipped."
                )
            if not frames:
                if survey.image_errors:
                    raise survey.image_errors[0]
                raise NoDataError(
                    "No se encontraron imágenes utilizables.",
                    detail=" ".join(survey.warnings),
                    hint="Amplía el intervalo o elige otro proveedor.",
                )
            size = write_atomic_chunks(
                out, _html(label, frames, width, height, area, assets, skipped), force=force
            )
    except OSError as exc:
        raise UsageError("No se pudo preparar el atlas.", detail=str(exc)) from exc
    return dict(
        file=str(out),
        bytes=size,
        frames=frames,
        skipped=skipped,
        years=sorted({f["year"] for f in frames if f["year"] is not None}),
        unique_images=len(assets),
    )
