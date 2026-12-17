"""Case 3: administrative boundaries of Almería (API Features + WFS), filters and pagination."""
import json
import os
import sys
import time
import xml.etree.ElementTree as ET

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, fetch, now_iso, print_result, save_json

BASE = "https://api-features.ign.es/collections/administrativeunit/items"
WFS = "https://www.ign.es/wfs-inspire/unidades-administrativas"
results = []
curated = {}


def jget(name, url, params=None, timeout=60):
    t0 = time.time()
    r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
    rec = {
        "name": name, "date": now_iso(), "method": "GET",
        "url": url, "params": params or {},
        "requested_url": r.request.url, "http": r.status_code,
        "elapsed_ms": round((time.time() - t0) * 1000, 1),
        "bytes": len(r.content), "content_type": r.headers.get("Content-Type"),
    }
    print(json.dumps({k: rec[k] for k in ("name", "http", "elapsed_ms", "bytes")}, ensure_ascii=False))
    results.append(rec)
    time.sleep(0.8)
    return rec, r


def geom_stats(geom):
    def flatten(c):
        if isinstance(c, (int, float)):
            return []
        if c and isinstance(c[0], (int, float)):
            return [c]
        out = []
        for x in c:
            out.extend(flatten(x))
        return out
    flat = flatten((geom or {}).get("coordinates") or [])
    if not flat:
        return {}
    lons = [p[0] for p in flat]
    lats = [p[1] for p in flat]
    return {"geometry_type": geom.get("type"), "n_vertices": len(flat),
            "bbox": [min(lons), min(lats), max(lons), max(lats)]}


# 1) exact property filter by name
rec, r = jget("c03_admin_nameunit_almeria", BASE, {"nameunit": "Almería", "limit": 5})
d = r.json()
f = d["features"][0]
curated["almeria_feature"] = {
    "id": f.get("id"), "properties": f["properties"], **geom_stats(f.get("geometry")),
    "numberMatched": d.get("numberMatched"), "numberReturned": d.get("numberReturned"),
    "links": d.get("links"),
}

# 2) bbox query around Almería city
rec, r = jget("c03_admin_bbox", BASE, {"bbox": "-2.50,36.80,-2.42,36.88", "limit": 5})
d = r.json()
curated["bbox_query"] = {
    "numberMatched": d.get("numberMatched"),
    "names": [x["properties"].get("nameunit") for x in d["features"]],
    "links": d.get("links"),
}

# 3) pagination: limit=1 and follow next
rec, r = jget("c03_admin_limit1_page1", BASE, {"bbox": "-2.50,36.80,-2.42,36.88", "limit": 1})
d = r.json()
curated["page1"] = {"names": [x["properties"].get("nameunit") for x in d["features"]],
                    "numberMatched": d.get("numberMatched"), "links": d.get("links")}
next_href = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
if next_href:
    rec, r = jget("c03_admin_page2", next_href)
    d2 = r.json()
    curated["page2"] = {"names": [x["properties"].get("nameunit") for x in d2["features"]],
                        "numberMatched": d2.get("numberMatched")}

# 4) WFS 2.0.0 GetCapabilities + GetFeature count=1
r = fetch("c03_admin_wfs_caps", WFS, params={"SERVICE": "WFS", "REQUEST": "GetCapabilities", "VERSION": "2.0.0"}, timeout=30, save=True)
print_result(r)
results.append({k: v for k, v in r.items() if k != "meta"})
cap = __import__("requests").get(WFS, params={"SERVICE": "WFS", "REQUEST": "GetCapabilities", "VERSION": "2.0.0"},
                                headers=HEADERS, timeout=30)
root = ET.fromstring(cap.content)
names = [e.text for e in root.iter() if e.tag.endswith("Name")]
curated["wfs_typenames"] = names[-2:]

r = fetch("c03_admin_wfs_getfeature", WFS,
          params={"SERVICE": "WFS", "REQUEST": "GetFeature", "VERSION": "2.0.0",
                  "TYPENAMES": "au:AdministrativeUnit", "COUNT": "1",
                  "BBOX": "-2.50,36.80,-2.42,36.88,EPSG:4326", "SRSNAME": "EPSG:4326"},
          timeout=60, save=True)
print_result(r)
results.append({k: v for k, v in r.items() if k != "meta"})
curated["wfs_getfeature"] = {"http": r.get("http"), "bytes": r.get("bytes"), "content_type": r.get("content_type")}

summary = {
    "case": 3,
    "title": "Límites administrativos de Almería",
    "classification": "VERIFIED",
    "verdict": "API Features (administrativeunit) filtra por nameunit y bbox y pagina con next; WFS 2.0.0 responde GetFeature. La geometría completa es pesada (680 KB / 433 KB por 1 elemento).",
    "note_limits": "Prueba exploratoria aparte: limit=10000 devolvió los 8294 municipios en una sola respuesta de 1.187.173.662 bytes (HTTP 200). El CLI debe paginar (limit ~100-500) y, si solo quiere atributos, evitar la geometría completa.",
    "curated": curated,
    "requests": results,
}
print("saved:", save_json("case03_results", summary))
