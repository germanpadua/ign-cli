"""Sonda 19: compacta las muestras grandes para cumplir <50 KB por fichero."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda n: os.path.join(ROOT, "samples", n)

# 01: landing HTML -> resumen
d = json.load(open(P("api_01_entrypoints_raw.json"), encoding="utf-8"))
out = []
for r in d:
    body = r.pop("body", "") or ""
    r["head"] = body.replace("\n", " ")[:160]
    out.append(r)
json.dump(out, open(P("api_01_entrypoints_raw.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("01", os.path.getsize(P("api_01_entrypoints_raw.json")))

# 02: colecciones -> quitar links
d = json.load(open(P("api_02_collections_full.json"), encoding="utf-8"))
for k, v in d.items():
    for c in v["collections"]:
        c.pop("links", None)
    v.pop("top_links", None)
json.dump(d, open(P("api_02_collections_full.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("02", os.path.getsize(P("api_02_collections_full.json")))

# 08: SCNE APIs -> quitar links
d = json.load(open(P("api_08_scne_apis.json"), encoding="utf-8"))
for k, v in d.items():
    for c in v["collections"]:
        c.pop("links", None)
json.dump(d, open(P("api_08_scne_apis.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("08", os.path.getsize(P("api_08_scne_apis.json")))

# 11: capabilities -> recortar listas
d = json.load(open(P("api_11_capabilities_summary.json"), encoding="utf-8"))
for r in d:
    for key in ("layers", "featuretypes", "coverages", "tilematrixsets"):
        if isinstance(r.get(key), list):
            full = r[key]
            r[key + "_n"] = len(full)
            r[key] = full[:10]
json.dump(d, open(P("api_11_capabilities_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("11", os.path.getsize(P("api_11_capabilities_summary.json")))

p3 = P("api_03_openapi_processes.json")
if os.path.exists(p3) and os.path.getsize(p3) == 0:
    os.remove(p3)
    print("03 eliminado (0 bytes)")
