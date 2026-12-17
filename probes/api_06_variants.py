"""Sonda 06: variantes de parámetros para elevationProfile y coordinatesTransform."""
import sys, os, json, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def post_json(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    req.add_header("User-Agent", UA)
    req.add_header("Content-Type", "application/json")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            b = r.read(300000)
            return {"status": r.status, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                    "body": b.decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        b = e.read(4000)
        return {"status": e.code, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                "body": b.decode("utf-8", "replace")}

B = "https://api-processes.idee.es/processes/{}/execution"

tests = [
 ("elevationProfile", {"inputs": {"geom": "GEOMETRYCOLLECTION(POINT(-3.70379 40.41678),POINT(-3.68 40.43))", "formato": "wkt", "crs": 4326, "distance": 200, "withCoord": True, "withDistances": True}}),
 ("elevationProfile", {"inputs": {"geom": "MULTIPOINT((-3.70379 40.41678),(-3.68 40.43))", "formato": "wkt", "crs": 4326, "distance": 200, "withCoord": True, "withDistances": True}}),
 ("elevationProfile", {"inputs": {"geom": "LINESTRING(-3.70379 40.41678, -3.68 40.43)", "formato": "wkt", "crs": 4326, "distance": 200}}),
 ("coordinatesTransform", {"inputs": {"points": "-3.70379 40.41678", "source": 4326, "target": 25830}}),
 ("coordinatesTransform", {"inputs": {"points": "-3.70379,40.41678", "source": "4326", "target": "25830"}}),
 ("coordinatesTransform", {"inputs": {"points": "-3.70379,40.41678", "source": 4326, "target": 25830}}),
 ("coordinatesTransform", {"inputs": {"points": "440630 4474900", "source": 25830, "target": 4326}}),
 ("coordinatesTransform", {"inputs": {"points": "440630,4474900", "source": 25830, "target": 4326}}),
 ("coordinatesTransform", {"inputs": {"points": "-3.70379,40.41678", "source": 4258, "target": 25830}}),
 ("coordinatesTransform", {"inputs": {"points": "3.70379W,40.41678N", "source": 4326, "target": 25830}}),
]

out = []
for pid, payload in tests:
    r = post_json(B.format(pid), payload)
    print(f"{pid} | {r['status']} {r['bytes']}B {r['ms']}ms | {json.dumps(payload['inputs'])[:150]}")
    print("   ", r["body"][:500].replace("\n", " "))
    out.append({"process": pid, "payload": payload, **r})
    time.sleep(0.8)

with open(os.path.join(SAMPLES, "api_06_variants.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
