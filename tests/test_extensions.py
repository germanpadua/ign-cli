# SPDX-License-Identifier: MIT
import json
import struct

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.cli import main
from ign_cli.commands.agents import run_tool
from ign_cli.commands.catalog import addresses, units
from ign_cli.commands.terrain import surface
from ign_cli.errors import SchemaChangedError
from ign_cli.http import HttpResponse
from ign_cli.images import read_image_dimensions, verify_geotiff
from tests.image_helpers import make_jpeg, make_png, make_tiff
from tests.test_cli_phase3 import _patch_http


def invoke(*args, code=0):
    r = CliRunner().invoke(main, args)
    assert r.exit_code == code, r.output
    obj = json.loads(r.output)
    if not code:
        assert obj["meta"]["attribution"]
    return obj


def test_invalid_inputs(tmp_path):
    p = tmp_path / "p.json"
    p.write_text(json.dumps(dict(type="Point", coordinates=[10**400, 40])))
    invoke("elevation", "--points", str(p), "--dry-run", code=2)
    invoke("ortho", "--list-years", "--bbox", "bad", "--dry-run", code=2)
    invoke("ortho", "--list-years", "--year", "2020", code=2)
    invoke("reverse", "--lat", "nan", "--lon", "-3", code=2)
    invoke("geocode", "Madrid", "--id", "1", code=2)
    invoke("profile", "--track", str(p), "--dry-run", code=2)


def test_provider_catalog(monkeypatch):
    xml = b"""<WMS_Capabilities xmlns="http://www.opengis.net/wms"><Capability>
    <Layer><Name>unrelated</Name><Layer><Name>ortofoto_5000_1987</Name>
    <EX_GeographicBoundingBox><westBoundLongitude>-2</westBoundLongitude>
    <eastBoundLongitude>-1</eastBoundLongitude><southBoundLatitude>42</southBoundLatitude>
    <northBoundLatitude>43</northBoundLatitude></EX_GeographicBoundingBox></Layer></Layer>
    </Capability></WMS_Capabilities>"""

    def handler(req):
        assert req.url.host == "idena.navarra.es"
        return httpx.Response(200, headers={"content-type": "text/xml"}, content=xml)

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    args = ["ortho", "--provider", "navarra", "--coverage", "--bbox"]
    for box, label in [
        ("-3,40,-2,41", "outside"),
        ("-2,42,-1,43", "candidate"),
        ("-3,42,-1,43", "partial_extent"),
    ]:
        rows = invoke(*args, box)["results"]
        assert rows == [dict(layer="ortofoto_5000_1987", coverage=label)]
    assert len(invoke("ortho", "--list-providers")["results"]) >= 10


def test_compare_and_world(monkeypatch, tmp_path):
    def handler(req):
        w = int(req.url.params["WIDTH"])
        return httpx.Response(200, headers={"Content-Type": "image/png"}, content=make_png(w, w))

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    args = [
        "ortho",
        "--provider",
        "catalunya",
        "--bbox",
        "1,40,2,41",
        "--image-format",
        "png",
        "--size",
        "8x8",
    ]
    out = tmp_path / "a.png"
    invoke(*args, "--out", str(out), "--world-file")
    assert list(map(float, out.with_suffix(".pgw").read_text().split())) == [
        0.125,
        0,
        0,
        -0.125,
        1.0625,
        40.9375,
    ]
    assert (
        invoke(*args[:-2], "--coverage", "--year", "ortofoto_color_2024")["results"][0]["coverage"]
        == "sampled"
    )
    args += ["--compare", "ortofoto_color_2024", "ortofoto_color_2025"]
    assert len(invoke(*args, "--dry-run")["results"]) == 2
    pytest.importorskip("PIL.Image")
    obj = invoke(*args, "--force", "--out", str(out), "--provenance")
    assert len(obj["meta"]["request"]["requests"]) == 2
    assert read_image_dimensions(out.read_bytes()) == (16, 8)


def test_features(monkeypatch):
    item = dict(type="poblacion", id="5", lat=0, lng=0)
    assert addresses([item], True)[0]["lat"] is None

    def handler(req):
        assert req.url.host == "www.cartociudad.es"
        return httpx.Response(200, json={**item, "lat": 40, "lng": -3})

    _patch_http(monkeypatch, "ign_cli.commands.catalog", handler)
    assert invoke("geocode", "Madrid")["results"][0]["lon"] == -3
    assert invoke("reverse", "--lat", "40", "--lon", "-3")["results"][0]["id"] == "5"
    props = dict(
        inspireid_namespace="ES.SCNE.CLC",
        landcoverobservation_class="https://registro.idee.es/codelist/CODIIGEValue/161",
    )
    data = {"features": [dict(properties=props)]}
    parsed = units(data, False)
    assert parsed[0]["code"] == "161"
    assert parsed[0]["label"] == "Red viaria o ferroviaria"
    unknown_props = {
        **props,
        "landcoverobservation_class": "https://registro.idee.es/codelist/CODIIGEValue/998",
    }
    assert units({"features": [dict(properties=unknown_props)]}, False)[0]["label"] is None
    with pytest.raises(SchemaChangedError):
        units(data, True)


def test_landcover_siose_point_and_geojson(monkeypatch, tmp_path):
    ring = [[[-3.69, 40.41], [-3.68, 40.41], [-3.68, 40.42], [-3.69, 40.42], [-3.69, 40.41]]]
    feature = dict(
        id="lc-1",
        properties=dict(
            inspireid_namespace="ES.SCNE.CLC",
            inspireid_versionid="2017",
            landcoverobservation_observationdate="2016-01-01",
            landcoverobservation_class="https://registro.idee.es/codelist/CODIIGEValue/114",
        ),
        geometry=dict(type="Polygon", coordinates=ring),
    )
    seen_params: list[dict[str, str]] = []

    def handler(req):
        seen_params.append(dict(req.url.params))
        return httpx.Response(200, json=dict(features=[feature]))

    _patch_http(monkeypatch, "ign_cli.commands.catalog", handler)

    # BBox without --geometry/--out requests skipGeometry=true and returns SIOSE label + credit
    res_box = invoke("landcover", "--bbox", "-3.69,40.41,-3.68,40.42", "--limit", "5")
    assert seen_params[-1]["skipGeometry"] == "true"
    assert res_box["meta"]["attribution"] == "sioseAR 2016-2018 CC-BY 4.0 scne.es"
    assert res_box["results"][0]["label"] == "Zona verde urbana"
    assert "geometry" not in res_box["results"][0]

    # Point query: inside hides geometry by default; boundary adds warning; outside -> exit 3
    res_in = invoke("landcover", "--lat", "40.415", "--lon", "-3.685")
    assert "skipGeometry" not in seen_params[-1]
    assert int(seen_params[-1]["limit"]) >= 15
    assert res_in["results"][0]["point_relation"] == "inside"
    assert "geometry" not in res_in["results"][0]

    res_bd = invoke("landcover", "--lat", "40.41", "--lon", "-3.685")
    assert res_bd["results"][0]["point_relation"] == "boundary"
    assert res_bd["meta"]["warnings"]

    invoke("landcover", "--lat", "40.45", "--lon", "-3.685", code=3)

    # GeoJSON --out writes atomically, rejects overwrite without --force, preserves on bad geometry
    out = tmp_path / "siose.geojson"
    res_out = invoke("landcover", "--bbox", "-3.69,40.41,-3.68,40.42", "--out", str(out))
    assert res_out["meta"]["stats"]["file"] == str(out)
    fc = json.loads(out.read_text(encoding="utf-8"))
    assert fc["type"] == "FeatureCollection"
    assert fc["features"][0]["properties"]["label"] == "Zona verde urbana"
    assert "geometry" in res_out["results"][0]

    invoke("landcover", "--bbox", "-3.69,40.41,-3.68,40.42", "--out", str(out), code=2)

    bad_feature = {**feature, "geometry": dict(type="Polygon", coordinates=[ring[0][:-1]])}
    _patch_http(
        monkeypatch,
        "ign_cli.commands.catalog",
        lambda _: httpx.Response(200, json=dict(features=[bad_feature])),
    )
    previous = out.read_bytes()
    invoke("landcover", "--bbox", "-3.69,40.41,-3.68,40.42", "--out", str(out), "--force", code=7)
    assert out.read_bytes() == previous

    # Invalid argument combinations fail offline with exit 2
    for args in [
        ["landcover", "--dry-run"],
        ["landcover", "--bbox", "-3.69,40.41,-3.68,40.42", "--lat", "40.41", "--lon", "-3.68"],
        ["landcover", "--lat", "40.41", "--dry-run"],
        ["landcover", "--bbox", "-3.69,40.41,-3.68,40.42", "--force", "--dry-run"],
    ]:
        invoke(*args, code=2)

    # MCP supports lat/lon and excludes file parameters
    body, error = run_tool("landcover", dict(lat=40.413, lon=-3.683, dry_run=True))
    assert not error and json.loads(body)["results"][0]["dry_run"]
    with pytest.raises(ValueError):
        run_tool("landcover", dict(bbox="-3.7,40.4,-3.69,40.41", out="x.geojson"))


@pytest.mark.parametrize("gpx", [True, False])
def test_route(gpx, monkeypatch, tmp_path):
    path = tmp_path / "route"
    path.write_text(
        '<gpx xmlns="urn:example"><trk><trkseg><trkpt lat="40" lon="-3"/>'
        '<trkpt lat="40" lon="-3.001"/><trkpt lat="40.001" lon="-3.001"/>'
        "</trkseg></trk></gpx>"
        if gpx
        else json.dumps(
            dict(type="LineString", coordinates=[[-3, 40], [-3.001, 40], [-3.001, 40.001]])
        )
    )

    def handler(req):
        return httpx.Response(200, json=dict(values=[1, -9999, 30]))

    _patch_http(monkeypatch, "ign_cli.commands.profile", handler)
    result = invoke("profile", "--track", str(path), "--distance", "150")
    stats = result["meta"]["stats"]
    assert stats["elevation_gain_m"] == 0 and stats["coverage_pct"] == 66.67
    assert 195 < stats["total_distance_m"] < 198
    assert result["results"][1]["lon"] == -3.001
    invoke("profile", "--track", str(path), "--from", "40,-3", code=2)


def test_terrain(monkeypatch, tmp_path):
    def handler(req):
        return httpx.Response(200, json=dict(values=[1, 2, 3, 4]))

    _patch_http(monkeypatch, "ign_cli.commands.terrain", handler)
    dest = tmp_path / "test.obj"
    invoke("terrain", "--grid", "2", "--bbox", "-3,40,-2.99,40.01", "--out", str(dest))
    assert dest.read_text().splitlines()[-2:] == ["f 1 2 3", "f 2 4 3"]
    assert surface([1, 1, 1, 1], 2, 5, 5, True).count(b"facet normal 0.0 0.0 1.0") == 2


def test_provenance():
    a = HttpResponse(200, b"abc", {}, "a", "GET", 5, cached=True)
    b = HttpResponse(200, b"de", {}, "b", "GET", 6)
    result = HttpResponse.aggregate([a, b]).provenance_dict()
    assert result["bytes"] == 5 and result["elapsed_ms"] == 11 and not result["cached"]
    assert [r["url"] for r in result["requests"]] == ["a", "b"]


def test_geotiff():
    bounds = [0, 0, 200, 200]
    assert not verify_geotiff(make_tiff(), bounds, 25, 8, 8)

    def build(crs, dx=25, dy=25, origin=(0, 200)):
        return (
            b"II*\x00"
            + struct.pack("<IH", 8, 3)
            + struct.pack("<HHII", 34735, 3, 8, 50)
            + struct.pack("<HHII", 33550, 12, 3, 66)
            + struct.pack("<HHII", 33922, 12, 6, 90)
            + bytes(4)
            + struct.pack("<8H", 1, 1, 0, 1, 3072, 0, 1, crs)
            + struct.pack("<9d", dx, dy, 0, 0, 0, 0, origin[0], origin[1], 0)
        )

    assert verify_geotiff(build(25830), bounds, 25, 8, 8)
    non_aligned = [439758.39, 4473503.40, 440187.06, 4474061.79]
    assert verify_geotiff(
        build(
            25830,
            dx=(non_aligned[2] - non_aligned[0]) / 17,
            dy=(non_aligned[3] - non_aligned[1]) / 22,
            origin=(non_aligned[0], non_aligned[3]),
        ),
        non_aligned,
        25,
        17,
        22,
    )
    with pytest.raises(SchemaChangedError):
        verify_geotiff(build(25831), bounds, 25, 8, 8)
    with pytest.raises(SchemaChangedError):
        verify_geotiff(build(25830), [1000, 0, 1200, 200], 25, 8, 8)
    with pytest.raises(SchemaChangedError):
        verify_geotiff(build(25830, dx=27, dy=27), bounds, 25, 8, 8)
    with pytest.raises(SchemaChangedError):
        verify_geotiff(build(25830, dx=5616.89, dy=6065.17), bounds, 25, 1, 1)
    with pytest.raises(SchemaChangedError):
        verify_geotiff(build(25830, dx=float("nan"), dy=25), bounds, 25, 8, 8)


def test_discovery():
    schema = invoke("describe", "profile")["results"][0]["inputSchema"]["properties"]
    assert schema["dry_run"]["type"] == "boolean"
    body, error = run_tool("elevation", dict(lat=40, lon=-3, dry_run=True))
    assert not error and json.loads(body)["results"][0]["dry_run"]
    body, error = run_tool("elevation", dict(lat=40, lon=-3, bbox=None, dry_run=True))
    assert not error and json.loads(body)["results"][0]["dry_run"]
    _, error = run_tool("geocode", dict(address=None, dry_run=True))
    assert error
    for name, args in [("bounds", dict(out="file")), ("profile", dict(track="path")), ("mcp", {})]:
        with pytest.raises(ValueError):
            run_tool(name, args)


def test_regional_series_and_axes():
    rows = invoke(
        "ortho", "--provider", "canarias", "--coverage", "--bbox", "-15.44,28.10,-15.43,28.11"
    )["results"]
    assert rows[0]["coverage"] == "candidate" and rows[-1]["coverage"] == "outside"
    args = ["ortho", "--bbox", "-3.72,40.40,-3.68,40.43", "--dry-run"]
    madrid = invoke(*args, "--provider", "madrid-ciudad", "--layer", "ORTO_1927_E10000_08_10")[
        "results"
    ][0]
    assert madrid["params"]["CRS"] == "CRS:84"
    assert madrid["params"]["BBOX"] == "-3.72,40.4,-3.68,40.43"
    assert invoke(*args, "--year", "1956")["results"][0]["params"]["LAYERS"] == "AMS_1956-1957"
    balears = invoke(*args, "--provider", "balears", "--compare", "1984", "2018")["results"]
    assert [r["params"]["LAYERS"] for r in balears] == ["0", "1"]
    invoke(*args, "--provider", "balears", "--year", "2023", code=2)


def test_blank_probe(monkeypatch):
    def handler(req):
        return httpx.Response(
            200, headers={"content-type": "image/png"}, content=make_png(128, 128, blank=True)
        )

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    result = invoke(
        "ortho",
        "--coverage",
        "--year",
        "2020",
        "--image-format",
        "png",
        "--bbox",
        "-4,40,-3,41",
        "--provenance",
    )
    assert result["results"][0]["coverage"] == "unknown"
    assert result["meta"]["request"]["http_status"] == 200


def test_dem_mismatch_preserves_output(monkeypatch, tmp_path):
    def handler(req):
        return httpx.Response(
            200, headers={"content-type": "image/tiff"}, content=make_tiff(34, 44)
        )

    _patch_http(monkeypatch, "ign_cli.commands.dem", handler)
    out = tmp_path / "terrain.tif"
    out.write_bytes(b"old")
    invoke(
        "dem",
        "--bbox",
        "439800,4474600,440000,4474800",
        "--crs",
        "25830",
        "--res",
        "25",
        "--out",
        str(out),
        "--force",
        code=7,
    )
    assert out.read_bytes() == b"old"


def test_multibatch(monkeypatch, tmp_path):
    sizes = iter([100, 1])

    def handler(req):
        return httpx.Response(200, json={"values": [42] * next(sizes)})

    _patch_http(monkeypatch, "ign_cli.commands.elevation", handler)
    data = dict(
        type="FeatureCollection",
        features=[dict(type="Feature", geometry=dict(type="Point", coordinates=[-3, 40]))] * 101,
    )
    path = tmp_path / "points.json"
    path.write_text(json.dumps(data))
    result = invoke("elevation", "--points", str(path), "--provenance")
    assert len(result["results"]) == 101
    assert len(result["meta"]["request"]["requests"]) == 2


def test_local_catalogs_resolve_without_network():
    providers = invoke("ortho", "--list-providers")["results"]
    local = {p["provider"]: p["years"] for p in providers if p["catalog"] == "local"}
    assert {
        "asturias",
        "cantabria",
        "galicia",
        "extremadura",
        "castilla-la-mancha",
        "valencia",
        "canarias",
        "balears",
    } <= local.keys()
    for name, years in local.items():
        args = ["ortho", "--provider", name]
        rows = invoke(*args, "--list-years")["results"]
        assert [row["year"] for row in rows] == years
        for row in rows:
            req = invoke(*args, "--layer", row["layer"], "--bbox", "-4,40,-3,41", "--dry-run")[
                "results"
            ][0]
            assert req["url"] == row["url"] and req["url"].startswith("https://")
            assert req["params"]["LAYERS"] == row["wms_layer"]
    clm = invoke(
        "ortho",
        "--provider",
        "castilla-la-mancha",
        "--coverage",
        "--bbox",
        "-4.04,39.85,-4.02,39.87",
    )
    status = {r["year"]: r["coverage"] for r in clm["results"]}
    assert status[1929] == "outside" and status[1956] == "candidate"


@pytest.mark.parametrize(
    ("provider", "layer", "host"),
    [
        ("madrid", "fotosAereasHistoricas_1970-1979_orto-1975-ed50", "idem.comunidad.madrid"),
        ("murcia", "1928-ruizdealda-murcia", "ortofotos-gis.carm.es"),
        ("murcia-urbana", "AlhamadeMurcia", "ortofotos-gis.carm.es"),
        ("castilla-y-leon", "Ortofoto_1956", "orto.wms.itacyl.es"),
        ("la-rioja", "ortofoto_1946", "ogc.larioja.org"),
    ],
)
def test_regional_getmap_routes(provider, layer, host):
    result = invoke(
        "ortho",
        "--provider",
        provider,
        "--layer",
        layer,
        "--coverage",
        "--bbox",
        "-4,40,-3,41",
        "--dry-run",
    )
    request = result["results"][0]
    assert request["url"].startswith("https://" + host + "/")
    assert request["params"]["FORMAT"] == "image/png"
    assert request["params"]["LAYERS"] == layer


def test_progressive_jpeg_is_not_evidence_of_coverage(monkeypatch):
    def handler(req):
        image = make_jpeg(128, 128, blank=True).replace(b"\xff\xc0", b"\xff\xc2")
        return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=image)

    _patch_http(monkeypatch, "ign_cli.commands.ortho", handler)
    result = invoke(
        "ortho",
        "--provider",
        "murcia-urbana",
        "--layer",
        "AlhamadeMurcia",
        "--coverage",
        "--bbox",
        "-1.51,37.84,-1.49,37.86",
        "--image-format",
        "jpeg",
    )
    row = result["results"][0]
    assert row["coverage"] == "unknown" and row["sample"] == "unchecked"
