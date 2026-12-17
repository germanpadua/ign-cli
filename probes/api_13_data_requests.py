"""Sonda 13: peticiones de datos reales a WMS, WMTS, WFS, WCS, TMS/XYZ, teselas vectoriales, CSW y ATOM."""
import sys, os, json, urllib.request, urllib.error, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def fetch(url, maxb=3_000_000, accept=None):
    rq = urllib.request.Request(url)
    rq.add_header("User-Agent", UA)
    if accept:
        rq.add_header("Accept", accept)
    t0 = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=90) as r:
            b = r.read(maxb)
            return {"url": url, "status": r.status, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                    "ct": r.headers.get("Content-Type"), "head_hex": b[:16].hex(),
                    "body": b}
    except urllib.error.HTTPError as e:
        b = e.read(3000)
        return {"url": url, "status": e.code, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                "ct": e.headers.get("Content-Type") if e.headers else None, "body": b, "error": e.reason}
    except Exception as e:
        return {"url": url, "status": None, "bytes": 0, "ms": int((time.time()-t0)*1000), "error": str(e), "body": b""}

# Web Mercator tile for Madrid at z=13
lon, lat, z = -3.70379, 40.41678, 13
n = 2 ** z
tx = int((lon + 180.0) / 360.0 * n)
ty = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)

TESTS = [
 # WMS GetMap (EPSG:25830, bbox Madrid 1km)
 ("WMS GetMap IGNBase", "https://www.ign.es/wms-inspire/ign-base?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=IGNBaseTodo&STYLES=&CRS=EPSG:25830&BBOX=440000,4474300,441000,4475000&WIDTH=256&HEIGHT=256&FORMAT=image/png"),
 ("WMS GetMap PNOA-MA", "https://www.ign.es/wms-inspire/pnoa-ma?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=OI.OrthoimageCoverage&STYLES=&CRS=EPSG:25830&BBOX=440000,4474300,441000,4475000&WIDTH=256&HEIGHT=256&FORMAT=image/jpeg"),
 ("WMS GetMap MDT", "https://servicios.idee.es/wms-inspire/mdt?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=EL.ContourLine&STYLES=&CRS=EPSG:25830&BBOX=440000,4474300,441000,4475000&WIDTH=256&HEIGHT=256&FORMAT=image/png"),
 ("WMS GetMap corine", "https://servicios.idee.es/wms-inspire/ocupacion-suelo-historico?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=corine2018&STYLES=&CRS=EPSG:25830&BBOX=440000,4474300,441000,4475000&WIDTH=256&HEIGHT=256&FORMAT=image/png"),
 ("WMS GetFeatureInfo", "https://www.ign.es/wms-inspire/ign-base?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetFeatureInfo&LAYERS=IGNBaseTodo&QUERY_LAYERS=IGNBaseTodo&CRS=EPSG:25830&BBOX=440000,4474300,441000,4475000&WIDTH=256&HEIGHT=256&I=128&J=128&INFO_FORMAT=text/plain"),
 # WMTS GetTile
 ("WMTS GetTile ign-base EPSG:25830", "https://www.ign.es/wmts/ign-base?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=IGNBaseTodo&STYLE=default&TILEMATRIXSET=EPSG:25830&TILEMATRIX=12&TILEROW=1538&TILECOL=2168&FORMAT=image%2Fpng"),
 ("WMTS GetTile pnoa-ma EPSG:3857", f"https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=OI.OrthoimageCoverage&STYLE=default&TILEMATRIXSET=EPSG:3857&TILEMATRIX={z}&TILEROW={ty}&TILECOL={tx}&FORMAT=image%2Fjpeg"),
 ("WMTS GetTile mdt", f"https://servicios.idee.es/wmts/mdt?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=Elevaciones&STYLE=default&TILEMATRIXSET=GoogleMapsCompatible&TILEMATRIX={z}&TILEROW={ty}&TILECOL={tx}&FORMAT=image%2Fpng"),
 # WFS GetFeature json
 ("WFS GetFeature AU", "https://www.ign.es/wfs-inspire/unidades-administrativas?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=au:AdministrativeUnit&COUNT=1&OUTPUTFORMAT=application/json&SRSNAME=EPSG:4326"),
 ("WFS GetFeature NGBE", "https://www.ign.es/wfs-inspire/ngbe?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=gn:NamedPlace&COUNT=2&OUTPUTFORMAT=application/json"),
 ("WFS GetFeature Hidro", "https://servicios.idee.es/wfs-inspire/hidrografia?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=hy-p:Watercourse&COUNT=1&OUTPUTFORMAT=application/json"),
 ("WFS GetFeature carreteras", "https://servicios.idee.es/wfs-inspire/transportes?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=tn-ro:RoadLink&COUNT=1&OUTPUTFORMAT=application/json"),
 # WCS GetCoverage MDT 5m (subset 25830)
 ("WCS GetCoverage MDT", "https://servicios.idee.es/wcs-inspire/mdt?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&COVERAGEID=Elevacion25830_5&SUBSET=X(440000,440300)&SUBSET=Y(4474300,4474600)&FORMAT=image/tiff"),
 ("WCS GetCapabilities MDS", "https://wcs-mds.idee.es/mds?SERVICE=WCS&VERSION=2.0.1&REQUEST=DescribeCoverage&COVERAGEID=mds05"),
 # TMS / XYZ
 ("TMS pnoa-ma", f"https://tms-pnoa-ma.idee.es/1.0.0/pnoa-ma/{z}/{tx}/{(n-1-ty)}.jpeg"),
 ("TMS ign-base", f"https://tms-ign-base.idee.es/1.0.0/IGNBaseTodo/{z}/{tx}/{(n-1-ty)}.jpeg"),
 ("XYZ mdt", f"https://xyz-mdt.idee.es/1.0.0/raster-dem/{z}/{tx}/{ty}.png"),
 # teselas vectoriales
 ("VT mapabase", "https://vt-mapabase.idee.es/1.0.0/mapabase/14/8022/6158.pbf"),
 ("VT btn", "https://vt-btn.idee.es/1.0.0/btn/tile/14/6158/8022.pbf"),
 # CSW
 ("CSW GetCapabilities", "https://www.idee.es/csw-inspire-idee/srv/spa/csw?SERVICE=CSW&REQUEST=GetCapabilities&VERSION=2.0.2"),
 ("CSW GetRecords", "https://www.idee.es/csw-inspire-idee/srv/spa/csw?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetRecords&TYPENAMES=csw:Record&ELEMENTSETNAME=summary&MAXRECORDS=2&RESULTTYPE=results&OUTPUTSCHEMA=http://www.opengis.net/cat/csw/2.0.2"),
 # ATOM
 ("ATOM ds.es.xml", "https://www.ign.es/atom/ds.es.xml"),
 # WPS
 ("WPS CartoCiudad caps", "https://www.cartociudad.es/wps/WebProcessingService?SERVICE=WPS&REQUEST=GetCapabilities&VERSION=1.0.0"),
]

out = []
for name, url in TESTS:
    r = fetch(url)
    b = r.pop("body")
    r["name"] = name
    r["head_text"] = b[:400].decode("utf-8", "replace").replace("\n", " ") if b else ""
    r["head_b64"] = None
    print("=" * 70)
    print(f"{r.get('status')} | {r.get('bytes')}B | {r.get('ms')}ms | {r.get('ct')} | {name}")
    print("   ", r["head_text"][:260])
    out.append(r)
    time.sleep(0.8)

json.dump(out, open(os.path.join(SAMPLES, "api_13_data_requests.json"), "w"), ensure_ascii=False, indent=2)
print("TOTAL", len(out), "OK", sum(1 for x in out if x.get("status") == 200))
