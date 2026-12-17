"""Catalog of IDEE/IGN APIs: landing pages, processes, collections (compact sample)."""
import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, now_iso, save_json

catalog = {"date": now_iso(), "sources": {}, "processes": [], "features_ign": [], "features_idee": [],
           "coverages": [], "maps_idee": [], "maps_ign": []}

r = requests.get("https://api-processes.idee.es/processes", params={"limit": 100}, headers=HEADERS, timeout=30)
catalog["sources"]["processes"] = {"url": r.url, "http": r.status_code, "bytes": len(r.content)}
if r.ok:
    for p in r.json().get("processes", []):
        catalog["processes"].append({"id": p["id"], "title": p.get("title"), "description": (p.get("description") or "")[:160]})

for key, url in [
    ("features_ign", "https://api-features.ign.es/collections"),
    ("features_idee", "https://api-features.idee.es/collections"),
    ("coverages", "https://api-coverages.idee.es/collections"),
    ("maps_idee", "https://api-maps.idee.es/collections"),
    ("maps_ign", "https://api-maps.ign.es/collections"),
]:
    rr = requests.get(url, headers=HEADERS, timeout=30)
    catalog["sources"][key] = {"url": rr.url, "http": rr.status_code, "bytes": len(rr.content)}
    if not rr.ok:
        continue
    for c in rr.json().get("collections", []):
        item = {"id": c.get("id"), "title": c.get("title")}
        if key == "coverages":
            item["description"] = (c.get("description") or "")[:190]
        catalog[key].append(item)

out = save_json("00_catalog", catalog)
print(json.dumps({"catalog": out, "processes": len(catalog["processes"]),
                  "features_ign": len(catalog["features_ign"]), "features_idee": len(catalog["features_idee"]),
                  "coverages": len(catalog["coverages"]), "maps_idee": len(catalog["maps_idee"]),
                  "maps_ign": len(catalog["maps_ign"])}, ensure_ascii=False))
