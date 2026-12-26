# SPDX-License-Identifier: MIT
"""Offline verification of catalogue updates and use of last valid metadata."""

import json

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.adapters.imagery import PROVIDERS, REGIONS
from ign_cli.cli import main
from tests.test_cli_phase3 import _patch_http


def invoke(cache, *args, code=0):
    result = CliRunner().invoke(main, ["--cache-dir", str(cache), *args])
    assert result.exit_code == code, result.output
    return json.loads(result.output)


def catalog(*layers):
    items = "".join(
        f"""<Layer><Name>{key}</Name><Title>{title}</Title>
    <EX_GeographicBoundingBox>
    <westBoundLongitude>-9</westBoundLongitude><eastBoundLongitude>-7</eastBoundLongitude>
    <southBoundLatitude>41</southBoundLatitude><northBoundLatitude>44</northBoundLatitude>
    </EX_GeographicBoundingBox></Layer>"""
        for key, title in layers
    )
    return httpx.Response(
        200,
        headers={"content-type": "application/xml"},
        text=f"""
    <WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">
    <Service><AccessConstraints>CC BY</AccessConstraints></Service><Capability>
    <Request><GetMap><Format>image/png</Format></GetMap></Request>
    <Layer>{items}</Layer></Capability></WMS_Capabilities>""",
    )


def test_registry_and_preview(tmp_path):
    services = invoke(tmp_path, "providers", "list")["results"]
    assert {v["provider"] for v in services} == set(PROVIDERS)
    assert len(REGIONS) == 17
    assert {k for names in REGIONS.values() for k in names} <= PROVIDERS.keys()
    plan = invoke(tmp_path, "providers", "refresh", "galicia", "--dry-run")["results"][0]
    assert len(plan["urls"]) == 2 and all(
        u.startswith("https://ideg.xunta.gal/") for u in plan["urls"]
    )
    assert not list(tmp_path.iterdir())
    invoke(tmp_path, "providers", "refresh", "madrid", "--no-cache", code=2)
    invoke(tmp_path, "providers", "info", code=2)
    invoke(tmp_path, "providers", "list", "pnoa", code=2)


def test_check_refresh_and_consumers(monkeypatch, tmp_path):
    base = [("PNOA2020", "PNOA 2020"), ("PNOA2019", "PNOA 2019")]
    _patch_http(monkeypatch, "ign_cli.commands.providers", lambda _: catalog(*base))
    result = invoke(tmp_path, "providers", "refresh", "pnoa")["results"][0]
    assert result["saved"] and result["layer_count"] == 2
    path = tmp_path / "providers" / "pnoa.json"
    original = path.read_bytes()
    base[:] = [("PNOA2020", "PNOA 2020 · 25 cm"), ("PNOA2025", "PNOA 2025")]
    checked = invoke(tmp_path, "providers", "check", "pnoa")["results"][0]
    assert not checked["saved"] and path.read_bytes() == original
    assert checked["changes"] == {
        "added": ["PNOA2025"],
        "removed": ["PNOA2019"],
        "changed": ["PNOA2020"],
    }
    invoke(tmp_path, "providers", "refresh", "pnoa")
    info = invoke(tmp_path, "providers", "info", "pnoa")["results"][0]
    assert info["layers"][0]["resolution_cm"] == 25
    assert info["layers"][0]["access_constraints"] == "CC BY"

    def fail(_):
        pytest.fail("No network expected with a valid snapshot")

    for module in ["ortho", "timeline"]:
        _patch_http(monkeypatch, "ign_cli.commands." + module, fail)
    listing = invoke(tmp_path, "ortho", "--list-years")
    assert listing["meta"]["cached"]
    assert listing["results"] == info["layers"]
    data = invoke(tmp_path, "timeline", "--provider", "pnoa", "--lat", "42.8", "--lon", "-8.5")
    assert data["meta"]["stats"]["requests"] == 0 and data["meta"]["cached"]
    assert [r["year"] for r in data["results"]] == [2020, 2025]
    assert invoke(tmp_path, "providers", "info", "pnoa", "--no-cache")["results"][0]["layers"] == []
    base.clear()
    invoke(tmp_path, "providers", "refresh", "pnoa", code=7)
    assert invoke(tmp_path, "providers", "info", "pnoa")["results"][0] == info


def test_series_update_is_all_or_nothing(tmp_path, monkeypatch):
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if len(calls) == 4:
            return catalog(("2", "Footprint"))
        return catalog(("1", "Image"), ("2", "Footprint"))

    _patch_http(monkeypatch, "ign_cli.commands.providers", handler)
    result = invoke(tmp_path, "providers", "refresh", "galicia", "--provenance")
    assert len(result["meta"]["request"]["requests"]) == 2
    path = tmp_path / "providers" / "galicia.json"
    original = path.read_bytes()
    invoke(tmp_path, "providers", "refresh", "galicia", code=7)
    assert len(calls) == 4 and path.read_bytes() == original
    data = json.loads(original)
    data["layers"][0]["url"] = "https://example.org/untrusted"
    path.write_text(json.dumps(data))
    listing = invoke(tmp_path, "ortho", "--provider", "galicia", "--list-years")
    assert not listing["meta"]["cached"]
    assert all(r["url"].startswith("https://ideg.xunta.gal/") for r in listing["results"])


def test_mixed_wms_coordinate_units(monkeypatch, tmp_path):
    def handler(req):
        xml = catalog(("ORTO_2016", "2016"), ("ORTO_2017", "2017")).text
        xml = xml.replace("-9</westBound", "420139</westBound")
        xml = xml.replace(
            "</EX_GeographicBoundingBox>",
            """</EX_GeographicBoundingBox>
            <BoundingBox CRS="EPSG:4326" minx="40" miny="-4" maxx="41" maxy="-3"/>""",
            1,
        )
        return httpx.Response(200, headers={"Content-Type": "text/xml"}, text=xml)

    _patch_http(monkeypatch, "ign_cli.commands.providers", handler)
    result = invoke(tmp_path, "providers", "refresh", "madrid-ciudad")["results"][0]
    assert result["unknown_extents"] == ["ORTO_2017"]
    layers = invoke(
        tmp_path,
        "ortho",
        "--provider",
        "madrid-ciudad",
        "--coverage",
        "--bbox",
        "-3.8,40.2,-3.6,40.5",
    )["results"]
    assert layers[0]["extent"] == [-4, 40, -3, 41]
    assert [r["coverage"] for r in layers] == ["candidate", "unknown"]


def test_expired_copy_visible_without_silently_serving_it(monkeypatch, tmp_path):
    _patch_http(monkeypatch, "ign_cli.commands.providers", lambda _: catalog(("PNOA2019", "2019")))
    invoke(tmp_path, "providers", "refresh", "pnoa")
    path = tmp_path / "providers" / "pnoa.json"
    old = json.loads(path.read_bytes())
    old["saved_at"] = 1
    path.write_text(json.dumps(old))
    info = invoke(tmp_path, "providers", "info", "pnoa")["results"][0]
    assert info["snapshot_current"] is False
    assert info["layers"][0]["layer"] == "PNOA2019"
    _patch_http(monkeypatch, "ign_cli.commands.ortho", lambda _: catalog(("PNOA2020", "2020")))
    assert invoke(tmp_path, "ortho", "--list-years")["results"][0]["layer"] == "PNOA2020"


def test_wms_extent_inheritance_and_nested_duplicates(monkeypatch, tmp_path):
    xml = """<WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">
    <Capability><Request><GetMap><Format>image/png</Format></GetMap></Request>
    <Layer><Title>Root</Title>
      <EX_GeographicBoundingBox>
        <westBoundLongitude>-8</westBoundLongitude><eastBoundLongitude>-2</eastBoundLongitude>
        <southBoundLatitude>36</southBoundLatitude><northBoundLatitude>39</northBoundLatitude>
      </EX_GeographicBoundingBox>
      <Layer><Name>ortofotografia_1956-1957_pancromatico</Name>
        <Layer><Name>ortofotografia_1956-1957_pancromatico</Name>
          <EX_GeographicBoundingBox>
            <westBoundLongitude>-7.5</westBoundLongitude><eastBoundLongitude>-1.6</eastBoundLongitude>
            <southBoundLatitude>35.9</southBoundLatitude><northBoundLatitude>38.7</northBoundLatitude>
          </EX_GeographicBoundingBox>
        </Layer>
      </Layer>
      <Layer><Name>ortofotografia_1956_inherited</Name></Layer>
      <Layer><Name>ortofotografia_1956_bad_box</Name>
        <EX_GeographicBoundingBox>
          <westBoundLongitude>420139</westBoundLongitude><eastBoundLongitude>460956</eastBoundLongitude>
          <southBoundLatitude>4459615</southBoundLatitude><northBoundLatitude>4500891</northBoundLatitude>
        </EX_GeographicBoundingBox>
      </Layer>
    </Layer></Capability></WMS_Capabilities>"""
    _patch_http(
        monkeypatch,
        "ign_cli.commands.providers",
        lambda _: httpx.Response(200, headers={"Content-Type": "text/xml"}, text=xml),
    )
    res = invoke(tmp_path, "providers", "refresh", "andalucia-1956")["results"][0]
    assert res["saved"] is True
    assert res["unknown_extents"] == ["ortofotografia_1956_bad_box"]
    info = invoke(tmp_path, "providers", "info", "andalucia-1956")["results"][0]
    by_layer = {row["layer"]: row for row in info["layers"]}
    assert by_layer["ortofotografia_1956-1957_pancromatico"]["extent_source"] == (
        "EX_GeographicBoundingBox"
    )
    assert by_layer["ortofotografia_1956-1957_pancromatico"]["extent"] == [-7.5, 35.9, -1.6, 38.7]
    assert by_layer["ortofotografia_1956_inherited"]["extent_source"] == "inherited"
    assert by_layer["ortofotografia_1956_inherited"]["extent"] == [-8.0, 36.0, -2.0, 39.0]
    assert by_layer["ortofotografia_1956_bad_box"]["extent_source"] == "unknown"
    _patch_http(
        monkeypatch,
        "ign_cli.commands.ortho",
        lambda _: pytest.fail("No network expected with valid snapshot"),
    )
    cov = invoke(
        tmp_path,
        "ortho",
        "--provider",
        "andalucia-1956",
        "--coverage",
        "--bbox",
        "-6.0,37.0,-5.5,37.5",
    )["results"]
    cov_map = {row["layer"]: row["coverage"] for row in cov}
    assert cov_map["ortofotografia_1956-1957_pancromatico"] == "candidate"
    assert cov_map["ortofotografia_1956_inherited"] == "candidate"
    assert cov_map["ortofotografia_1956_bad_box"] == "unknown"
