# SPDX-License-Identifier: MIT
"""Unified JSON/NDJSON stdout envelope, stderr errors, and atomic file writes."""

from __future__ import annotations

import errno
import json
import os
import sys
import tempfile
from collections.abc import Iterable
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

from ign_cli.config import OutputFormat
from ign_cli.errors import IgnCliError, UsageError

_DIAGNOSTICS_SINK: ContextVar[list[dict[str, Any]] | None] = ContextVar(
    "ign_cli_diagnostics_sink", default=None
)


def set_diagnostics_sink(sink: list[dict[str, Any]]) -> Token[list[dict[str, Any]] | None]:
    """Attach a per-invocation list to collect --verbose HTTP diagnostics."""
    return _DIAGNOSTICS_SINK.set(sink)


def reset_diagnostics_sink(token: Token[list[dict[str, Any]] | None]) -> None:
    """Restore the previous diagnostics sink."""
    _DIAGNOSTICS_SINK.reset(token)


def record_diagnostic(entry: dict[str, Any]) -> None:
    """Append a diagnostic entry to the active invocation sink if present."""
    sink = _DIAGNOSTICS_SINK.get()
    if sink is not None:
        sink.append(entry)


def now_iso() -> str:
    """Return current UTC timestamp formatted as ISO-8601."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_envelope(
    command: str,
    results: list[dict[str, Any]],
    *,
    source: str,
    attribution: str,
    elapsed_ms: int = 0,
    cached: bool = False,
    retrieved_at: str | None = None,
    crs: str | None = None,
    stats: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
    request: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the unified stdout envelope required for every data command."""
    if not attribution.strip():
        raise ValueError("attribution must be non-empty")

    meta: dict[str, Any] = {
        "source": source,
        "attribution": attribution,
        "retrieved_at": retrieved_at or now_iso(),
        "cached": cached,
        "elapsed_ms": elapsed_ms,
    }
    if crs is not None:
        meta["crs"] = crs
    if stats is not None:
        meta["stats"] = stats
    if warnings:
        meta["warnings"] = warnings
    if request is not None:
        meta["request"] = request

    return {
        "command": command,
        "ok": True,
        "results": results,
        "meta": meta,
    }


def format_output(envelope: dict[str, Any], fmt: OutputFormat) -> str:
    """Serialize an envelope to compact JSON, indented JSON, or NDJSON."""
    if fmt == "json":
        return json.dumps(envelope, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if fmt == "pretty":
        return json.dumps(envelope, ensure_ascii=False, allow_nan=False, indent=2)
    if fmt == "ndjson":
        results = envelope.get("results", [])
        attribution = envelope.get("meta", {}).get("attribution")
        lines = []
        for item in results:
            row = dict(item)
            if attribution and "attribution" not in row:
                row["attribution"] = attribution
            lines.append(
                json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            )
        return "\n".join(lines)
    raise ValueError(f"Unsupported output format: {fmt!r}")


def emit_success(
    envelope: dict[str, Any],
    fmt: OutputFormat,
    *,
    stream: TextIO | None = None,
) -> None:
    """Write formatted success output to stdout."""
    target = stream if stream is not None else sys.stdout
    rendered = format_output(envelope, fmt)
    if rendered:
        target.write(rendered + "\n")
    target.flush()


def emit_diagnostics(
    diagnostics: list[dict[str, Any]],
    *,
    stream: TextIO | None = None,
) -> None:
    """Write JSON diagnostics array to stderr."""
    if not diagnostics:
        return
    target = stream if stream is not None else sys.stderr
    rendered = json.dumps(
        {"diagnostics": diagnostics},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    target.write(rendered + "\n")
    target.flush()


def emit_error(
    error: IgnCliError,
    *,
    diagnostics: list[dict[str, Any]] | None = None,
    stream: TextIO | None = None,
) -> None:
    """Write canonical JSON error payload to stderr."""
    target = stream if stream is not None else sys.stderr
    payload = error.to_error_dict()
    if diagnostics:
        payload["diagnostics"] = diagnostics
    rendered = json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    target.write(rendered + "\n")
    target.flush()


def write_atomic_bytes(path: Path, data: bytes, *, force: bool = False) -> int:
    """Write bytes atomically via a temporary file in the destination directory."""
    return write_atomic_chunks(path, (data,), force=force)


def write_atomic_chunks(path: Path, chunks: Iterable[bytes], *, force: bool = False) -> int:
    """Publish a sequence of chunks without holding the whole output in RAM."""
    if path.exists() and not force:
        raise UsageError(
            f"El fichero de salida ya existe: {path}",
            hint="Usa --force para sobrescribir.",
        )

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".ign-cli-", dir=str(path.parent))
    except OSError as exc:
        raise UsageError(
            f"No se pudo escribir el fichero de salida: {path}",
            detail=str(exc),
        ) from exc

    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            total = 0
            for chunk in chunks:
                total += handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
        if force:
            os.replace(tmp_path, path)
        else:
            try:
                os.link(tmp_path, path)
            except FileExistsError as exc:
                raise UsageError(
                    f"El fichero de salida ya existe: {path}",
                    hint="Usa --force para sobrescribir.",
                ) from exc
            except OSError as exc:
                unsupported_errnos = {
                    errno.EPERM,
                    errno.EOPNOTSUPP,
                    errno.EXDEV,
                    errno.EMLINK,
                    getattr(errno, "ENOTSUP", errno.EOPNOTSUPP),
                }
                if exc.errno not in unsupported_errnos:
                    raise
                raise UsageError(
                    f"No se puede garantizar la publicación atómica exclusiva en {path.parent}.",
                    detail=str(exc),
                    hint=(
                        "Usa un directorio en un sistema de ficheros compatible con enlaces duros "
                        "o pasa --force."
                    ),
                ) from exc
            finally:
                tmp_path.unlink(missing_ok=True)
    except UsageError:
        tmp_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        tmp_path.unlink(missing_ok=True)
        raise UsageError(
            f"No se pudo escribir el fichero de salida: {path}",
            detail=str(exc),
        ) from exc
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return total
