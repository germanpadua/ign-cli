"""Sonda 05: ejecución real de procesos de api-processes.idee.es (elevación, perfil, transformación, etc.)."""
import sys, os, json, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, TIMEOUT, SAMPLES

def post_json(url, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("User-Agent", UA)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read(200000)
            return {"status": r.status, "bytes": len(b), "ctype": r.headers.get("Content-Type"),
                    "ms": int((time.time()-t0)*1000), "body": b.decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        b = e.read(6000)
        return {"status": e.code, "bytes": len(b), "ctype": e.headers.get("Content-Type") if e.headers else None,
                "ms": int((time.time()-t0)*1000), "body": b.decode("utf-8", "replace")}

BASE = "https://api-processes.idee.es/processes/{}/execution"

CASES = [
 ("getElevation", {"inputs": {"geom": "POINT(-3.70379 40.41678)", "formato": "wkt", "crs": 4326, "withCoord": True}}),
 ("getElevation", {"inputs": {"geom": "MULTIPOINT((-3.70379 40.41678),(-3.69000 40.42000))", "formato": "wkt", "crs": 4326, "withCoord": True}}),
 ("elevationProfile", {"inputs": {"geom": "LINESTRING(-3.70379 40.41678, -3.68000 40.43000)", "formato": "wkt", "crs": 4326, "distance": 200, "withCoord": True, "withDistances": True}}),
 ("coordinatesTransform", {"inputs": {"points": "-3.70379,40.41678", "source": 4326, "target": 25830}}),
 ("coordinatesTransform", {"inputs": {"points": "440630,4474900", "source": 25830, "target": 4326}}),
 ("unitConversion", {"inputs": {"degrees": "40.41678", "convertto": "dms"}}),
 ("echo", {"inputs": {"cadena": "hola ign-cli"}}),
 ("simplifiedStatistics", {"inputs": {"bbox": [-3.71, 40.41, -3.69, 40.42], "crs": 4326}}),
 ("bufferElevation", {"inputs": {"geom": "POINT(-3.70379 40.41678)", "formato": "wkt", "crs": 4326, "distancia": 500, "estadisticas": True}}),
]

out = []
for pid, payload in CASES:
    r = post_json(BASE.format(pid), payload)
    print("=" * 70)
    print(f"POST {pid} -> {r['status']} {r['bytes']}B {r['ms']}ms {r['ctype']}")
    print("  req:", json.dumps(payload, ensure_ascii=False)[:200])
    print("  res:", r["body"][:700].replace("\n", " "))
    out.append({"process": pid, "payload": payload, **r})
    time.sleep(1.0)

with open(os.path.join(SAMPLES, "api_05_processes_exec.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

# obtener mas detalle: /jobs
req = urllib.request.Request("https://api-processes.idee.es/jobs?f=json")
req.add_header("User-Agent", UA)
try:
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        b = r.read()
        print("=" * 70); print("JOBS", r.status, len(b)); print(b[:600].decode())
except urllib.error.HTTPError as e:
    print("JOBS", e.code, e.read(500).decode("utf-8", "replace"))
