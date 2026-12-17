"""Sonda 10: API-Coverages — openapi, parametros de subset y descarga real."""
import sys, os, json, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def get(url, maxb=2000000):
    rq = urllib.request.Request(url)
    rq.add_header("User-Agent", UA)
    t0 = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=90) as r:
            b = r.read(maxb)
            return r.status, len(b), r.headers.get("Content-Type"), b, int((time.time()-t0)*1000)
    except urllib.error.HTTPError as e:
        b = e.read(2000)
        return e.code, len(b), e.headers.get("Content-Type") if e.headers else None, b, int((time.time()-t0)*1000)

st, n, ct, b, ms = get("https://api-coverages.idee.es/openapi")
print("openapi", st, n, ct)
j = json.loads(b)
for p, v in j.get("paths", {}).items():
    print("  ", p, list(v.keys()))
    for m, d in v.items():
        params = [x.get("name") for x in d.get("parameters", [])]
        if params:
            print("       ", m, params)

# links de una coleccion
st, n, ct, b, ms = get("https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB")
print("collection", st, n)
cj = json.loads(b)
print("  links:", [(l.get("rel"), l.get("href")) for l in cj.get("links", [])])
print("  extents:", json.dumps(cj.get("extent", cj.get("extents", {})), ensure_ascii=False)[:600])

MADRID = "-3.71,40.41,-3.69,40.42"
tests = [
 f"https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?bbox={MADRID}&f=GeoTIFF",
 f"https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?bbox={MADRID}",
 f"https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?subset=Lat(40.41,40.42)&subset=Long(-3.71,-3.69)&f=GeoTIFF",
 f"https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?subset=lat(40.41:40.42)&subset=long(-3.71:-3.69)&f=GeoTIFF",
 f"https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?bbox={MADRID}&f=GTiff",
]
for u in tests:
    st, n, ct, b, ms = get(u)
    print("=" * 70)
    print(st, n, ms, ct, u[:170])
    print("   head:", b[:20], "|", b[:200].decode("utf-8", "replace").replace("\n", " ") if "json" in str(ct) or "html" in str(ct) or "text" in str(ct) else "")
    time.sleep(0.5)
