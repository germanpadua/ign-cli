# SPDX-License-Identifier: MIT
import json
from pathlib import Path

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.adapters.timeline import interval, regional_providers
from ign_cli.cli import main
from ign_cli.commands.agents import run_tool
from tests.image_helpers import make_png
from tests.test_cli_phase3 import _patch_http

AREA = ["--lat", "42.88", "--lon", "-8.54"]
CITY = dict(
    id="28005", type="Municipio", muniCode="28005", comunidadAutonomaCode="13", lat=40.48, lng=-3.37
)


def invoke(*args, code=0):
    res = CliRunner().invoke(main, args)
    assert res.exit_code == code, res.output
    return json.loads(res.output)


def catalog(*names):
    layers = "".join(f"<Layer><Name>{name}</Name></Layer>" for name in names)
    return httpx.Response(
        200,
        headers={"content-type": "text/xml"},
        text=f"<WMS_Capabilities><Capability><Layer>{layers}</Layer></Capability></WMS_Capabilities>",
    )


def test_place_auto_and_alias(monkeypatch):
    def handler(req):
        if req.url.host == "www.cartociudad.es":
            assert req.url.params["q"] == "Alcalá"
            return httpx.Response(200, json=CITY)
        if req.url.host == "www.ign.es":
            return catalog("PNOA2020", "AMS_1956-1957", "SIGPAC")
        assert req.url.host == "idem.comunidad.madrid"
        return catalog("fotosAereas_orto-1975", "other")

    _patch_http(monkeypatch, "ign_cli.commands.timeline", handler)
    data = invoke("ortho", "timeline", "--place", "Alcalá", "--radius", "500", "--provenance")
    assert [r["year"] for r in data["results"]] == [1956, 1975, 2020, None]
    assert data["meta"]["stats"]["providers"] == ["pnoa", "madrid"]
    assert len(data["meta"]["request"]["requests"]) == 3
    assert regional_providers({**CITY, "muniCode": "28079"})[-1] == "madrid-ciudad"


def test_partial_results_and_reverse(monkeypatch):
    def handler(req):
        if req.url.host == "www.cartociudad.es":
            assert req.url.path.endswith("/reverseGeocode")
            return httpx.Response(200, json={**CITY, "comunidadAutonomaCode": "12"})
        return httpx.Response(500)

    _patch_http(monkeypatch, "ign_cli.commands.timeline", handler)
    obj = invoke("timeline", *AREA, "--from", "1957", "--to", "1957", "--retries", "0")
    assert [r["layer"] for r in obj["results"]] == ["1956"]
    assert "pnoa" in obj["meta"]["warnings"][0]
    invoke("timeline", *AREA, "--provider", "pnoa", "--retries", "0", code=5)


def test_dry_run_and_invalid_modes(tmp_path):
    out = tmp_path / "atlas.html"
    plan = invoke("atlas", "--place", "Madrid", "--dry-run", "--limit", "3", "--out", str(out))
    assert plan["results"][0]["max_requests"] == 7 and not out.exists()
    for args in [
        [],
        ["--lat", "40"],
        ["--place", " "],
        [*AREA, "--place", "Bilbao"],
        [*AREA, "--from", "2001", "--to", "1984"],
        ["--bbox", "1,40,2,41", "--radius", "1"],
    ]:
        invoke("timeline", *args, "--dry-run", code=2)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("AMS_1956-1957", (1956, 1957)),
        ("Ortofoto_1973-83", (1973, 1983)),
        ("2020 - 25 cm", (2020, 2020)),
        ("foto", (None, None)),
    ],
)
def test_interval(name, expected):
    assert interval("other", dict(layer=name)) == expected


def test_mixed_layer_metadata():
    from ign_cli.adapters.timeline import metadata
    from ign_cli.commands.timeline import choose

    assert interval("euskadi", dict(layer="ORTO_1945_46_AMERICANO")) == (1945, 1946)
    assert interval("navarra", dict(layer="ortofoto_2500_1929")) == (1929, 1929)
    rows = [
        dict(year=2024, **metadata("catalunya", dict(layer=layer)))
        for layer in (
            "ortofoto_10cm_infraroig_2024",
            "ortofoto_50cm_color_2024",
            "ortofoto_25cm_color_2024",
        )
    ]
    assert choose(rows, 1) == [rows[2]]


def test_local_mcp():
    body, error = run_tool("timeline", dict(provider=["galicia"], lat=42.88, lon=-8.54))
    assert not error and len(json.loads(body)["results"]) == 2
    assert json.loads(body)["meta"]["stats"]["requests"] == 0


def test_atlas_safe_and_atomic(monkeypatch, tmp_path: Path):
    path = tmp_path / "atlas.html"

    def handler(req):
        if req.url.host == "www.cartociudad.es":
            return httpx.Response(200, json={**CITY, "lng": -8.54, "lat": 42.88})
        assert req.url.host == "ideg.xunta.gal"
        w, h = (int(req.url.params[k]) for k in ("WIDTH", "HEIGHT"))
        return httpx.Response(
            200,
            headers={"content-type": "image/png"},
            content=make_png(w, h, blank="1956" in req.url.path),
        )

    _patch_http(monkeypatch, "ign_cli.commands.timeline", handler)
    args = [
        "atlas",
        "--place",
        "</script><script>bad()</script>",
        "--provider",
        "galicia",
        "--out",
        str(path),
    ]
    result = invoke(*args)["results"][0]
    assert result["skipped"][0]["reason"] == "uniform"
    assert result["frames"][0]["year"] == 2002
    html = path.read_text()
    assert "data:image/png;base64," in html and "<script>bad()" not in html
    assert "default-src 'none'" in html
    invoke(*args, "--force", "--to", "1960", code=3)
    assert path.read_text() == html


def test_single_ortho_by_place(monkeypatch, tmp_path):
    def handler(req):
        if req.url.host == "www.cartociudad.es":
            return httpx.Response(200, json=CITY)
        assert req.url.params["LAYERS"] == "PNOA2020"
        return httpx.Response(200, headers={"content-type": "image/png"}, content=make_png())

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    data = invoke(
        "ortho",
        "--place",
        "Alcalá",
        "--year",
        "2020",
        "--image-format",
        "png",
        "--size",
        "8x8",
        "--out",
        str(tmp_path / "o.png"),
        "--provenance",
    )
    assert len(data["meta"]["request"]["requests"]) == 2
    assert data["results"][0]["bbox"][0] < -3.37


def test_single_ortho_by_place_rejects_existing_world_file_offline(monkeypatch, tmp_path):
    out = tmp_path / "o.jpg"
    out.with_suffix(".jgw").write_text("existing")
    _patch_http(
        monkeypatch,
        "ign_cli.commands.ortho",
        lambda _: pytest.fail("No network expected when world file already exists"),
    )
    invoke(
        "ortho",
        "--place",
        "Alcalá",
        "--year",
        "2020",
        "--world-file",
        "--out",
        str(out),
        code=2,
    )


def test_all_years_no_limit_or_network_during_preview(tmp_path):
    out = tmp_path / "atlas.html"
    args = ["atlas", *AREA, "--all-years", "--out", str(out), "--dry-run"]
    plan = invoke(*args)["results"][0]
    assert plan["all_years"] and plan["max_images"] is None and plan["max_requests"] is None
    invoke(*args, "--limit", "4", code=2)
    assert not out.exists()


def test_all_years_keeps_alternatives_and_falls_back(monkeypatch, tmp_path):
    out = tmp_path / "atlas.html"
    requested = []

    def handler(req):
        if req.url.params["REQUEST"] == "GetCapabilities":
            if req.url.host == "www.ign.es":
                return catalog(*[f"PNOA{year}" for year in range(2000, 2014)])
            return catalog(
                "fotosAereas_2000-25cm",
                "fotosAereas_2000-10cm",
                "fotosAereas_2001-25cm",
                "fotosAereas_2002-25cm",
            )
        key = req.url.params["LAYERS"]
        requested.append(key)
        if key == "fotosAereas_2000-10cm":
            return httpx.Response(500)
        return httpx.Response(
            200,
            headers={"content-type": "image/png"},
            content=make_png(960, 960, blank=key == "PNOA2001"),
        )

    _patch_http(monkeypatch, "ign_cli.commands.timeline", handler)
    result = invoke(
        "atlas",
        "--provider",
        "madrid",
        "--provider",
        "pnoa",
        "--all-years",
        "--bbox",
        "-3.1,39.99,-3,40.0666",
        "--retries",
        "0",
        "--provenance",
        "--out",
        str(out),
    )
    assert len(requested) == 18
    item = result["results"][0]
    assert item["years"] == list(range(2000, 2014))
    assert item["frames"][0]["resolution_cm"] == 25
    assert item["frames"][1]["provider"] == "madrid"
    assert item["unique_images"] == 1
    assert item["frames"][0]["duplicates"][0]["provider"] == "pnoa"
    assert sorted(s["reason"] for s in item["skipped"]) == [
        "duplicate",
        "duplicate",
        "error",
        "uniform",
    ]
    assert out.read_bytes().count(b"data:image/png;base64,") == 1
    assert result["meta"]["request"]["bytes"] > len(make_png(960, 960)) * 16


def test_identical_pixels_and_near_white():
    import struct
    import zlib

    from ign_cli.images import atlas_pixels, validate_png_structure
    from tests.image_helpers import _png_chunk

    def png(color_type, raw):
        data = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, color_type, 0, 0, 0))
            + _png_chunk(b"IDAT", zlib.compress(raw))
            + _png_chunk(b"IEND", b"")
        )
        validate_png_structure(data)
        return atlas_pixels(data)

    assert png(0, bytes([0, 24, 55])) == png(2, bytes([1, 24, 24, 24, 31, 31, 31]))
    assert png(0, bytes([0, 254, 255]))[1] == 1
    assert png(6, bytes([0, 20, 20, 20, 0, 40, 40, 40, 255]))[1] == 0.5


def test_similar_images_are_kept():
    from ign_cli.atlas import _flag_similar, _select

    rows = [
        dict(
            provider=k, asset=k, year=1980, band=None, layer=k, background_pct=0, resolution_cm=res
        )
        for k, res in (("x", 50), ("y", 20))
    ]
    frames, skipped = _select(rows)
    _flag_similar(frames, {"x": [1, 20, 60], "y": [2, 21, 59]})
    assert not skipped and len(frames) == 2
    assert frames[0]["preferred"] and frames[0]["provider"] == "y"
    assert frames[1]["similar_to"]["provider"] == "y"


def test_layer_space_encoding(monkeypatch, tmp_path):
    def handler(req):
        assert b"Villalbilla%201958" in req.url.query
        return httpx.Response(200, headers={"content-type": "image/png"}, content=make_png())

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    invoke(
        "ortho",
        "--provider",
        "madrid",
        "--layer",
        "fotosAereasHistoricas_1950-1959_Villalbilla 1958",
        "--bbox",
        "-3.405,40.46,-3.334,40.52",
        "--image-format",
        "png",
        "--size",
        "8x8",
        "--out",
        str(tmp_path / "1958.png"),
    )


def test_atlas_viewer_features_and_invariants(monkeypatch, tmp_path: Path):
    from importlib.resources import files

    template = files("ign_cli").joinpath("atlas.html").read_text(encoding="utf-8")
    assert "data:image/png;base64," not in template
    assert template.count("__ATLAS_IMAGES__") == 1
    assert template.count("__ATLAS_DATA__") == 1
    assert template.index("__ATLAS_IMAGES__") < template.index("__ATLAS_DATA__")

    def handler(req):
        if req.url.host == "www.cartociudad.es":
            return httpx.Response(200, json={**CITY, "lng": -8.54, "lat": 42.88})
        w, h = (int(req.url.params[k]) for k in ("WIDTH", "HEIGHT"))
        return httpx.Response(
            200,
            headers={"content-type": "image/png"},
            content=make_png(w, h, blank=False),
        )

    _patch_http(monkeypatch, "ign_cli.commands.timeline", handler)
    out = tmp_path / "single.html"
    invoke(
        "atlas",
        "--place",
        "Santiago",
        "--provider",
        "galicia",
        "--limit",
        "1",
        "--out",
        str(out),
    )
    html = out.read_text(encoding="utf-8")
    csp = (
        '<meta http-equiv="Content-Security-Policy" '
        'content="default-src \'none\'; script-src \'unsafe-inline\'; '
        'style-src \'unsafe-inline\'; img-src data:">'
    )
    assert csp in html
    for marker in (
        'data-mode="side"',
        'data-mode="overlay"',
        'data-mode="split"',
        'id="swap"',
        'id="play"',
        'id="exportView"',
        'id="timeline"',
        'id="scalebar"',
        'id="providerFilter"',
        'id="bandFilter"',
        'id="themeToggle"',
        'id="fullscreen"',
    ):
        assert marker in html, f"missing {marker}"
    marker_start = '<script type="application/json" id="data">'
    start = html.index(marker_start) + len(marker_start)
    end = html.index("</script>", start)
    payload = json.loads(html[start:end])
    assert len(payload["frames"]) == 1
    assert payload["label"] == "Santiago"
