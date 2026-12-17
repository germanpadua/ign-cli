"""Sonda 09: consultas reales a API-Features (items/queryables/paginación), API-Maps (map) y API-Coverages."""
import sys, os, json, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def req(url, maxb=400000, accept="application/json"):
    rq = urllib.request.Request(url)
    rq.add_header("User-Agent", UA)
    rq.add_header("Accept", accept)
    t0 = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=60) as r:
            b = r.read(maxb)
            return {"url": url, "status": r.status, "bytes": len(b), "ct": r.headers.get("Content-Type"),
                    "ms": int((time.time()-t0)*1000), "body": b, "headers": dict(r.headers)}
    except urllib.error.HTTPError as e:
        b = e.read(3000)
        return {"url": url, "status": e.code, "bytes": len(b), "ct": e.headers.get("Content-Type") if e.headers else None,
                "ms": int((time.time()-t0)*1000), "body": b, "headers": dict(e.headers) if e.headers else {}}
    except Exception as e:
        return {"url": url, "status": None, "error": str(e), "body": b""}

MADRID = "-3.71,40.41,-3.69,40.42"
tests = [
 # API-Features IGN
 "https://api-features.ign.es/collections/administrativeunit/items?bbox=%s&limit=2" % MADRID,
 "https://api-features.ign.es/collections/administrativeunit/items?limit=1&f=json",
 "https://api-features.ign.es/collections/administrativeunit/queryables",
 "https://api-features.ign.es/collections/namedplace/items?bbox=%s&limit=2" % MADRID,
 "https://api-features.ign.es/collections/namedplace/items?limit=2",
 "https://api-features.ign.es/collections/nuc/items?limit=1",
 "https://api-features.ign.es/collections/nuc/items?bbox=%s&limit=2&crs=http://www.opengis.net/def/crs/EPSG/0/25830" % MADRID,
 "https://api-features.ign.es/collections/red_ergnss/items?limit=1",
 "https://api-features.ign.es/collections/administrativeboundary/items?bbox=%s&limit=1" % MADRID,
 # API-Features SCNE
 "https://api-features.idee.es/collections/address/items?bbox=%s&limit=2" % MADRID,
 "https://api-features.idee.es/collections/roadlink/items?bbox=%s&limit=2" % MADRID,
 "https://api-features.idee.es/collections/watercourse/items?bbox=%s&limit=1" % MADRID,
 "https://api-features.idee.es/collections/landcoverunit/items?bbox=%s&limit=1" % MADRID,
 "https://api-features.idee.es/collections/address/queryables",
 # API-Maps
 "https://api-maps.ign.es/collections",
 "https://api-maps.ign.es/collections/mtn_rasterizado/map?bbox=%s&width=256&height=256&f=png" % MADRID,
 "https://api-maps.ign.es/collections/mtn_rasterizado/map?bbox=%s&width=256&height=256" % MADRID,
 "https://api-maps.ign.es/collections/fondo/map?bbox=%s&width=64&height=64&f=png" % MADRID,
 # API-Coverages
 "https://api-coverages.idee.es/collections",
 "https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?bbox=%s&subset=Lat(40.41,40.42)&subset=Long(-3.71,-3.69)&f=json" % MADRID,
 "https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?bbox=%s&f=json" % MADRID,
]
out = []
for u in tests:
    r = req(u)
    body = r["body"]
    print("=" * 70)
    print(f"{r.get('status')} | {r.get('bytes')}B | {r.get('ms')}ms | {r.get('ct')} | {u[:150]}")
    if body and "json" in str(r.get("ct")):
        print("   ", body[:500].decode("utf-8", "replace").replace("\n", " "))
    elif body:
        print("    magic/head:", body[:24])
    elif r.get("error"):
        print("    ERR", r["error"])
    r2 = {k: v for k, v in r.items() if k not in ("body", "headers")}
    r2["head_hex"] = body[:16].hex() if body else ""
    r2["json_keys"] = None
    if body and "json" in str(r.get("ct")):
        try:
            j = json.loads(body)
            r2["json_keys"] = list(j.keys())[:12]
            if "features" in j:
                r2["n_features"] = len(j["features"])
                r2["has_next"] = any(l.get("rel") == "next" for l in j.get("links", []))
        except Exception:
            pass
    if "Link" in r.get("headers", {}):
        r2["link"] = r["headers"]["Link"]
    out.append(r2)
    time.sleep(0.7)

json.dump(out, open(os.path.join(SAMPLES, "api_09_ogcapi_queries.json"), "w"), ensure_ascii=False, indent=2)
