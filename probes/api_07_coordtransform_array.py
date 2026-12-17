"""Sonda 07: coordinatesTransform con 'points' como array (ejemplo del openapi)."""
import sys, os, json, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def post(payload):
    req = urllib.request.Request("https://api-processes.idee.es/processes/coordinatesTransform/execution",
                                 data=json.dumps(payload).encode(), method="POST")
    req.add_header("User-Agent", UA)
    req.add_header("Content-Type", "application/json")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read(20000)
            return r.status, len(b), int((time.time()-t0)*1000), b.decode()
    except urllib.error.HTTPError as e:
        return e.code, 0, int((time.time()-t0)*1000), e.read(2000).decode("utf-8", "replace")

tests = [
 {"inputs": {"points": [239137.87096444578, 4142432.544063674], "source": 23030, "target": 25830}},
 {"inputs": {"points": [-3.70379, 40.41678], "source": 4326, "target": 25830}},
 {"inputs": {"points": [440630, 4474900], "source": 25830, "target": 4326}},
 {"inputs": {"points": [-3.70379, 40.41678], "source": 4258, "target": 25830}},
 {"inputs": {"points": [-3.70379, 40.41678], "source": 4326, "target": 4258}},
 {"inputs": {"points": [440630, 4474900], "source": 25830, "target": 4258}},
 {"inputs": {"points": [[-3.71, 40.41], [-3.69, 40.42]], "source": 4326, "target": 25830}},
]
out = []
for t in tests:
    st, n, ms, body = post(t)
    print(st, n, f"{ms}ms", json.dumps(t, ensure_ascii=False)[:120])
    print("   ", body.replace("\n", " ")[:400])
    out.append({"payload": t, "status": st, "bytes": n, "ms": ms, "body": body})
    time.sleep(0.7)
json.dump(out, open(os.path.join(SAMPLES, "api_07_coordtransform_array.json"), "w"), ensure_ascii=False, indent=2)
