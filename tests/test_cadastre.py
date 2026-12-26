# SPDX-License-Identifier: MIT
"""Small, synthetic WFS 2.0 responses, with latitude first on the wire."""

import json

import httpx
import pytest
from click.testing import CliRunner

from ign_cli.cli import main
from ign_cli.commands.agents import run_tool
from tests.test_cli_phase3 import _patch_http

REF = "0123456AB1234C"
EXT = "40 -4 41 -4 41 -3 40 -3 40 -4"
HOLE = "40.2 -3.8 40.2 -3.6 40.4 -3.6 40.4 -3.8 40.2 -3.8"


def patch(exterior=EXT, hole=None):
    def ring(kind, coords):
        return f"""<gml:{kind}><gml:LinearRing><gml:posList srsDimension="2" count="5">
        {coords}</gml:posList></gml:LinearRing></gml:{kind}>"""

    return (
        "<gml:PolygonPatch>"
        + ring("exterior", exterior)
        + (ring("interior", hole) if hole else "")
        + "</gml:PolygonPatch>"
    )


def member(ref=REF, patches=None, building=False):
    key = "Building" if building else "CadastralParcel"
    attrs = (
        f"""<reference>{ref}</reference><currentUse>test</currentUse>
             <numberOfFloorsAboveGround/><OfficialArea><value uom="m2">700</value>
             <officialAreaReference>grossFloorArea</officialAreaReference></OfficialArea>"""
        if building
        else f"""<nationalCadastralReference>{ref}</nationalCadastralReference>
             <areaValue uom="m2">250</areaValue>"""
    )
    return f"""<member><{key}>{attrs}<gml:Surface srsName="urn:ogc:def:crs:EPSG::4326">
             <gml:patches>{patches or patch()}</gml:patches></gml:Surface></{key}></member>"""


def response(body):
    return httpx.Response(
        200,
        headers={"content-type": "text/xml"},
        text='<FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2">'
        + body
        + "</FeatureCollection>",
    )


def invoke(*args, code=0):
    r = CliRunner().invoke(main, args)
    assert r.exit_code == code, r.output
    return json.loads(r.output)


def mock(monkeypatch, handler):
    _patch_http(monkeypatch, "ign_cli.commands.cadastre", handler)


def test_parcel_holes_and_axes(monkeypatch, tmp_path):
    def handle(req):
        assert req.url.host == "ovc.catastro.meh.es"
        assert req.url.params["typenames"] == "cp:CadastralParcel"
        assert req.url.params["bbox"].endswith(",EPSG::4326")
        assert req.url.params["bbox"].startswith("40.")
        return response(member(patches=patch(hole=HOLE)))

    mock(monkeypatch, handle)
    path = tmp_path / "test.geojson"
    obj = invoke("parcel", "--lat", "40.5", "--lon", "-3.5", "--out", str(path))
    feature = json.loads(path.read_text())["features"][0]
    assert feature["geometry"] == obj["results"][0]["geometry"]
    assert feature["geometry"]["coordinates"][0][0] == [-4, 40]
    assert feature["properties"]["point_relation"] == "inside"
    assert feature["properties"]["parcel_area_m2"] == 250
    invoke("parcel", "--lat", "40.3", "--lon", "-3.7", code=3)
    boundary = invoke("parcel", "--lat", "40.2", "--lon", "-3.7")
    assert boundary["results"][0]["point_relation"] == "boundary"
    assert boundary["meta"]["warnings"]


def test_multiple_surfaces_and_shared_boundary(monkeypatch):
    east = patch("40 -3 41 -3 41 -2 40 -2 40 -3")
    other = patch("38 -4 39 -4 39 -3 38 -3 38 -4")
    mock(
        monkeypatch,
        lambda _: response(member(patches=patch() + other) + member("1123456AB1234C", east)),
    )
    data = invoke("parcel", "--lat", "40.5", "--lon", "-3", "--geometry")
    assert len(data["results"]) == 2
    assert data["results"][0]["geometry"]["type"] == "MultiPolygon"
    assert all(r["point_relation"] == "boundary" for r in data["results"])


@pytest.mark.parametrize(
    ("old", "bad"),
    [
        ("4326", "25830"),
        ("40 -3 40 -4", "40 -3 40 -3.5"),
        ('count="5"', 'count="4"'),
        ('uom="m2"', 'uom="km2"'),
        (REF, "1123456AB1234C"),
        ("41 -4", "NaN -4"),
    ],
)
def test_bad_upstream_preserves_destination(monkeypatch, tmp_path, old, bad):
    path = tmp_path / "parcel.geojson"
    path.write_bytes(b"keep")
    mock(monkeypatch, lambda _: response(member().replace(old, bad)))
    invoke("parcel", "--ref", REF, "--force", "--out", str(path), code=7)
    assert path.read_bytes() == b"keep"


@pytest.mark.parametrize(
    ("detail", "code"),
    [
        ("No records founded for BBOX and SRS provided", 3),
        ("No se ha encontrado la parcela 9999999ZZ9999Z para el huso 4326", 3),
        ("InvalidParameterValue", 5),
    ],
)
def test_exception_classification(monkeypatch, detail, code):
    mock(
        monkeypatch,
        lambda _: httpx.Response(
            200,
            headers={"Content-Type": "text/xml"},
            text=f"<ExceptionReport><ExceptionText>{detail}</ExceptionText></ExceptionReport>",
        ),
    )
    invoke("parcel", "--ref", REF, code=code)


def test_buildings_reference_and_geojson(monkeypatch, tmp_path):
    def handle(req):
        assert req.url.params["STOREDQUERY_ID"] == "GetBuildingByParcel"
        assert req.url.params["refcat"] == REF
        return response(member(building=True) + member(building=True))

    mock(monkeypatch, handle)
    path = tmp_path / "buildings.geojson"
    data = invoke("buildings", "--ref", REF + "0001XX", "--limit", "1", "--out", str(path))
    assert data["meta"]["stats"]["matched"] == 2
    assert len(json.loads(path.read_text())["features"]) == 1
    row = data["results"][0]
    assert row["floors_above_ground"] is None
    assert row["gross_floor_area_m2"] == 700
    assert "parcel_area_m2" not in row


def test_geocoding_and_readonly_mcp(monkeypatch):
    def handle(req):
        if req.url.host == "www.cartociudad.es":
            return httpx.Response(200, json=dict(type="portal", id="1", lat=40.5, lng=-3.5))
        assert req.url.params["typenames"] == "bu:Building"
        return response(member(building=True))

    mock(monkeypatch, handle)
    data = invoke("buildings", "--place", "Madrid", "--radius", "50", "--provenance")
    assert len(data["meta"]["request"]["requests"]) == 2
    body, error = run_tool("parcel", dict(ref=REF.lower(), dry_run=True))
    assert not error and json.loads(body)["results"][0]["params"]["refcat"] == REF
    with pytest.raises(ValueError):
        run_tool("buildings", dict(out="file"))


@pytest.mark.parametrize(
    "args",
    [
        ["parcel", "--ref", "123"],
        ["parcel", "--lat", "41"],
        ["buildings", "--bbox", "-5,40,-3,41"],
        ["buildings", "--ref", REF, "--radius", "100"],
        ["buildings", "--ref", REF, "--place", "Madrid"],
        ["buildings", "--force", "--ref", REF],
    ],
)
def test_invalid_modes_are_offline(args):
    invoke(*args, "--dry-run", code=2)
