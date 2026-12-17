"""Sonda 08: APIs OGC del SCNE (api-features.idee.es, api-maps.idee.es, api-coverages.idee.es)."""
import sys, os, json, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, TIMEOUT, SAMPLES

def get(url, maxb=6000000):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", UA)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            b = r.read(maxb)
            return r.status, len(b), r.headers.get("Content-Type"), b, int((time.time()-t0)*1000)
    except urllib.error.HTTPError as e:
        return e.code, 0, None, e.read(2000), int((time.time()-t0)*1000)

out = {}
for base in ["https://api-features.idee.es", "https://api-maps.idee.es", "https://api-coverages.idee.es"]:
    print("=" * 70)
    print("BASE", base)
    st, n, ct, b, ms = get(base)
    print(f"  landing {st} {n}B {ms}ms {ct}")
    if st == 200:
        try:
            j = json.loads(b)
            print("   title:", j.get("title"))
            print("   desc:", (j.get("description") or "")[:300])
        except Exception as e:
            print("   no-json", e)
    st, n, ct, b, ms = get(base + "/collections?limit=1000")
    print(f"  collections {st} {n}B {ms}ms {ct}")
    cols = []
    if st == 200:
        try:
            j = json.loads(b)
            for c in j.get("collections", []):
                cols.append({"id": c.get("id"), "title": c.get("title"),
                             "description": (c.get("description") or "")[:220],
                             "links": [l.get("rel") for l in c.get("links", [])]})
                print(f"    - {c.get('id')} | {c.get('title')} | {[l.get('rel') for l in c.get('links',[])]}")
        except Exception as e:
            print("   parse err", e, b[:300])
    st2, n2, ct2, b2, ms2 = get(base + "/conformance")
    print(f"  conformance {st2} {n2}B {ms2}ms")
    if st2 == 200:
        print("   conforms:", json.loads(b2).get("conformsTo")[:12])
    out[base] = {"landing": st, "collections_status": st, "collections_bytes": n,
                 "n": len(cols), "collections": cols,
                 "conformance_status": st2, "conformance_bytes": n2}
    time.sleep(1)

json.dump(out, open(os.path.join(SAMPLES, "api_08_scne_apis.json"), "w"), ensure_ascii=False, indent=2)
