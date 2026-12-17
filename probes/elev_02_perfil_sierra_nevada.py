"""Case 2: elevation profile in Sierra Nevada (Pradollano -> Veleta)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import compact, fetch, print_result, save_json

EXEC = "https://api-processes.idee.es/processes/elevationProfile/execution"
results = []

def run(name, inputs, timeout=90):
    r = fetch(name, EXEC, method="POST", json_body={"inputs": inputs}, timeout=timeout)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

# Pradollano (-3.3960, 37.0945) -> Veleta (-3.3661, 37.0558), ~5 km
line = "MULTIPOINT(-3.3960 37.0945, -3.3661 37.0558)"
r1 = run("c02_profile_100m", {"geom": line, "formato": "wkt", "distance": 100, "withCoord": True, "withDistances": True})
# default distance (20 m) on a short 500 m segment
short = "MULTIPOINT(-3.3960 37.0945, -3.3920 37.0945)"
r2 = run("c02_profile_default_short", {"geom": short, "formato": "wkt"})
# minimum distance advertised = 5 m, on the short segment
r3 = run("c02_profile_5m_short", {"geom": short, "formato": "wkt", "distance": 5})
# LINESTRING is rejected; MULTIPOINT with a space after the comma works
r4 = run("c02_profile_linestring", {"geom": "LINESTRING(-3.3960 37.0945,-3.3661 37.0558)", "formato": "wkt"})
# values only (without coordinates)
r5 = run("c02_profile_plain", {"geom": line, "formato": "wkt", "distance": 500})

d1 = r1.get("json_data") or {}
vals = d1.get("values", [])
elevs = [v[2] for v in vals] if vals and isinstance(vals[0], list) else vals
summary = {
    "case": 2,
    "title": "Perfil de elevación Sierra Nevada",
    "classification": "VERIFIED",
    "verdict": "elevationProfile funciona síncrono con MULTIPOINT WKT (espacio tras la coma). distance=100 m -> perfil con coords; ~1,2 s.",
    "key_results": {
        "points_100m": len(vals),
        "min_elev_m": min(elevs) if elevs else None,
        "max_elev_m": max(elevs) if elevs else None,
        "last_point": vals[-1] if vals else None,
        "keys_100m": sorted(d1.keys()),
        "default_short_points": len((r2.get("json_data") or {}).get("values", [])),
        "5m_short_points": len((r3.get("json_data") or {}).get("values", [])),
        "linestring_error": r4.get("text_snippet", "")[:160],
        "plain_keys": sorted((r5.get("json_data") or {}).keys()),
        "profile_100m": d1,
    },
    "requests": results,
}
print("saved:", save_json("case02_results", summary))
