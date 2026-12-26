# SPDX-License-Identifier: MIT
"""Image output helpers."""

from importlib import import_module
from io import BytesIO
from pathlib import Path
from types import ModuleType
from typing import Any

from ign_cli.errors import SchemaChangedError, UsageError
from ign_cli.geo import BBox
from ign_cli.output import write_atomic_bytes


def world_path(out: Path, fmt: str, force: bool) -> Path:
    sidecar = out.with_suffix(".jgw" if fmt == "jpeg" else ".pgw")
    if sidecar == out or sidecar.is_dir() or (sidecar.exists() and not force):
        raise UsageError(f"Destino de World File no disponible: {sidecar}")
    return sidecar


def world_bytes(box: BBox, w: int, h: int) -> bytes:
    dx = (box.max_x - box.min_x) / w
    dy = (box.min_y - box.max_y) / h
    return "".join(
        f"{n:.15g}\n" for n in (dx, 0, 0, dy, box.min_x + dx / 2, box.max_y + dy / 2)
    ).encode()


def save_image(
    out: Path, data: bytes, force: bool, sidecar: Path | None, box: BBox, w: int, h: int
) -> dict[str, Any]:
    info: dict[str, Any] = {"bytes": write_atomic_bytes(out, data, force=force)}
    if sidecar:
        write_atomic_bytes(sidecar, world_bytes(box, w, h), force=force)
        info["world_file"] = str(sidecar)
    return info


def image_module() -> ModuleType:
    try:
        return import_module("PIL.Image")
    except ImportError as exc:
        raise UsageError("Instala ign-cli[images] para comparar ortofotos.") from exc


def combine(images: list[bytes], w: int, h: int, fmt: str) -> bytes:
    Image = image_module()
    canvas = Image.new("RGB", (2 * w, h))
    try:
        for i, data in enumerate(images):
            with Image.open(BytesIO(data)) as img:
                canvas.paste(img.convert("RGB"), (i * w, 0))
        result = BytesIO()
        canvas.save(result, format=fmt, quality=95)
        return result.getvalue()
    except (OSError, ValueError) as exc:
        raise SchemaChangedError("No se pudo componer la comparativa.") from exc
