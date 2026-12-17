"""Sonda 02: listar colecciones completas de api-features, api-maps, api-processes."""
import sys, os, json, urllib.request, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, TIMEOUT, SAMPLES

def get_json(url, maxb=3_000_000):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        b = r.read(maxb)
        return r.status, len(b), json.loads(b)

out = {}
for name, base in [("features", "https://api-features.ign.es"),
                   ("maps", "https://api-maps.ign.es"),
                   ("processes", "https://api-processes.idee.es")]:
    st, size, j = get_json(base + "/collections?limit=500")
    cols = j.get("collections", [])
    print("=" * 70)
    print(f"{name}: status={st} bytes={size} n_collections={len(cols)} links={[l.get('rel') for l in j.get('links',[])]}")
    simp = []
    for c in cols:
        ids = c.get("id")
        title = c.get("title")
        desc = (c.get("description") or "")[:200]
        crs = c.get("crs")
        # link rels
        lrels = [l.get("rel") for l in c.get("links", [])]
        print(f"  - {ids} | {title} | crs={crs} | links={lrels}")
        simp.append({"id": ids, "title": title, "description": desc,
                     "crs": crs, "storageCrs": c.get("storageCrs"),
                     "links": c.get("links")})
    out[name] = {"status": st, "bytes": size, "n": len(cols), "top_links": j.get("links"), "collections": simp}

with open(os.path.join(SAMPLES, "api_02_collections_full.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("guardado")
