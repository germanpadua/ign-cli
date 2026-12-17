# SPDX-License-Identifier: MIT
"""Unit tests for output envelope, attribution, error serialization, and atomic writes."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from ign_cli.attribution import default_attribution, dem_attribution, pnoa_attribution
from ign_cli.errors import UsageError
from ign_cli.output import build_envelope, emit_error, format_output, write_atomic_bytes


def test_attribution_literals() -> None:
    assert pnoa_attribution() == "PNOA CC-BY 4.0 scne.es"
    assert pnoa_attribution(2023) == "PNOA 2023 CC-BY 4.0 scne.es"
    assert pnoa_attribution("AMS_1956-1957") == "AMS_1956-1957 CC-BY 4.0 scne.es"
    assert dem_attribution("mdt", 25) == "MDT25-cob2 2015-2021 CC-BY 4.0 scne.es"
    assert dem_attribution("mdt", 5) == "MDT05-cob1 2008-2015 CC-BY 4.0 scne.es"
    assert dem_attribution("mds", 5) == "MDS05 2008-2015 CC-BY 4.0 scne.es"
    assert default_attribution() == "CC-BY 4.0 scne.es"


def test_envelope_and_formats() -> None:
    env = build_envelope(
        "elevation",
        [{"lat": 36.84, "lon": -2.46, "elevation_m": 17.26}],
        source="api-processes.idee.es",
        attribution=default_attribution(),
        elapsed_ms=42,
        retrieved_at="2026-12-17T09:00:00Z",
    )
    compact = format_output(env, "json")
    assert json.loads(compact)["meta"]["attribution"] == "CC-BY 4.0 scne.es"

    pretty = format_output(env, "pretty")
    assert "\n  " in pretty
    assert json.loads(pretty) == json.loads(compact)

    ndjson = format_output(env, "ndjson")
    assert json.loads(ndjson) == {
        "lat": 36.84,
        "lon": -2.46,
        "elevation_m": 17.26,
        "attribution": "CC-BY 4.0 scne.es",
    }

    with pytest.raises(ValueError):
        build_envelope("elevation", [], source="x", attribution="   ")


def test_rejects_nan_and_emits_error() -> None:
    env = build_envelope(
        "elevation",
        [{"lat": 36.84, "lon": -2.46, "elevation_m": float("nan")}],
        source="api-processes.idee.es",
        attribution="CC-BY 4.0 scne.es",
    )
    with pytest.raises(ValueError):
        format_output(env, "json")

    buf = io.StringIO()
    emit_error(UsageError("BBox inválido", hint="min<max"), stream=buf)
    parsed = json.loads(buf.getvalue())
    assert parsed["error"]["code"] == "USAGE"
    assert parsed["error"]["hint"] == "min<max"


def test_write_atomic_bytes_and_force(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "tile.png"
    assert write_atomic_bytes(target, b"\x89PNG\r\n\x1a\n1234") == 12
    assert target.read_bytes().startswith(b"\x89PNG")

    with pytest.raises(UsageError):
        write_atomic_bytes(target, b"new", force=False)

    assert write_atomic_bytes(target, b"new", force=True) == 3
    assert target.read_bytes() == b"new"

    blocking_file = tmp_path / "not_a_dir"
    blocking_file.write_text("x", encoding="utf-8")
    with pytest.raises(UsageError):
        write_atomic_bytes(blocking_file / "out.png", b"data")
