"""Sonda 03: landing completos de las tres API OGC + /processes y rutas de openapi."""
import sys, os, json, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, TIMEOUT

def get(url, maxb=4_000_000):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", UA)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            b = r.read(maxb)
            return r.status, b, r.headers.get("Content-Type")
    except urllib.error.HTTPError as e:
        return e.code, e.read(3000), e.headers.get("Content-Type") if e.headers else None

for base in ["https://api-features.ign.es", "https://api-maps.ign.es", "https://api-processes.idee.es"]:
    print("=" * 70)
    print("LANDING", base)
    st, b, ct = get(base)
    j = json.loads(b)
    print(json.dumps(j, ensure_ascii=False, indent=1)[:3000])

print("=" * 70)
print("PROCESSES /processes")
st, b, ct = get("https://api-processes.idee.es/processes")
print(st, len(b), ct)
print(b[:4000].decode("utf-8", "replace"))

print("=" * 70)
for base in ["https://api-features.ign.es", "https://api-maps.ign.es", "https://api-processes.idee.es"]:
    st, b, ct = get(base + "/openapi")
    j = json.loads(b)
    paths = j.get("paths", {})
    print(f"OPENAPI {base} status={st} bytes={len(b)} paths={len(paths)}")
    for p in list(paths)[:40]:
        methods = list(paths[p].keys())
        print("   ", p, methods)
