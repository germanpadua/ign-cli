"""Sonda 15: CartoCiudad (geocoder reverse), CSW IGN, WMTS lidar, WCS MDS, WMS volcanes, ATOM item."""
import sys, os, json, urllib.request, urllib.error, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def fetch(url, maxb=1500000):
    rq = urllib.request.Request(url)
    rq.add_header("User-Agent", UA)
    t0 = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=90) as r:
            b = r.read(maxb)
            return {"url": url, "status": r.status, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                    "ct": r.headers.get("Content-Type"), "body": b}
    except urllib.error.HTTPError as e:
        return {"url": url, "status": e.code, "bytes": 0, "ms": int((time.time()-t0)*1000),
                "ct": None, "body": e.read(1500)}
    except Exception as e:
        return {"url": url, "status": None, "bytes": 0, "ms": int((time.time()-t0)*1000), "ct": None, "body": b"", "error": str(e)}

lon, lat, z = -3.70379, 40.41678, 13
n = 2 ** z
tx = int((lon + 180.0) / 360.0 * n)
ty = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)

T = [
 ("CartoCiudad candidates", "https://www.cartociudad.es/geocoder/api/geocoder/candidates?q=Puerta%20del%20Sol%20Madrid"),
 ("CartoCiudad find", "https://www.cartociudad.es/geocoder/api/geocoder/find?q=Puerta%20del%20Sol%2C%20Madrid&limit=1"),
 ("CartoCiudad reverse lon/lat", f"https://www.cartociudad.es/geocoder/api/geocoder/reverseGeocode?lon={lon}&lat={lat}"),
 ("CartoCiudad reverse coordinate", f"https://www.cartociudad.es/geocoder/api/geocoder/reverseGeocode?coordinate=-3.70379,40.41678"),
 ("CSW IGN capabilities", "https://www.ign.es/csw-inspire/srv/spa/csw?SERVICE=CSW&REQUEST=GetCapabilities&VERSION=2.0.2"),
 ("CSW IDEE GetRecordById", "https://www.idee.es/csw-inspire-idee/srv/spa/csw?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetRecordById&ID=spaignMDT05&ElementSetName=full&OUTPUTSCHEMA=http://www.isotc211.org/2005/gmd"),
 ("WMTS lidar tile", f"https://wmts-mapa-lidar.idee.es/lidar?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=EL.GridCoverageDSM&STYLE=default&TILEMATRIXSET=GoogleMapsCompatible&TILEMATRIX={z}&TILEROW={ty}&TILECOL={tx}&FORMAT=image%2Fpng"),
 ("WCS MDS GetCoverage", "https://wcs-mds.idee.es/mds?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&COVERAGEID=mds05&SUBSET=X(440000,440200)&SUBSET=Y(4474300,4474500)&FORMAT=image/tiff"),
 ("WMS volcanes GetMap", "https://wms-volcanologia.ign.es/volcanologia?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=gps&STYLES=&CRS=EPSG:4326&BBOX=-18.5,27.5,-13,29.5&WIDTH=256&HEIGHT=256&FORMAT=image/png"),
 ("WMS geofisica GetMap", "https://www.ign.es/wms-inspire/geofisica?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=Terremotos10dias&STYLES=&CRS=EPSG:4326&BBOX=-10,35,4,44&WIDTH=256&HEIGHT=256&FORMAT=image/png"),
 ("ATOM entry", "https://www.ign.es/atom/ds.es.xml"),
 ("WPS DescribeProcess", "https://www.cartociudad.es/wps/WebProcessingService?SERVICE=WPS&VERSION=1.0.0&REQUEST=DescribeProcess&IDENTIFIER=municipio"),
]
out = []
for name, u in T:
    r = fetch(u)
    b = r.pop("body")
    txt = b[:400].decode("utf-8", "replace").replace("\n", " ")
    print("=" * 70)
    print(f"{r['status']} | {r['bytes']}B | {r['ms']}ms | {r['ct']} | {name}")
    print("   ", txt[:250])
    r["name"] = name
    r["head"] = txt[:250]
    out.append(r)
    time.sleep(0.8)
json.dump(out, open(os.path.join(SAMPLES, "api_15_varios.json"), "w"), ensure_ascii=False, indent=2)
