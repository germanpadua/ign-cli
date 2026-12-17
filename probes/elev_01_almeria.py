"""Case 1: elevation of an Almería coordinate (api-processes getElevation + contrast)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import compact, fetch, print_result, save_json

EXEC = "https://api-processes.idee.es/processes/{}/execution"
results = []

def post(name, pid, inputs, timeout=60):
    r = fetch(name, EXEC.format(pid), method="POST", json_body={"inputs": inputs}, timeout=timeout)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

# 1) single point, WKT (the only working format)
r1 = post("c01_getelev_almeria", "getElevation", {"geom": "POINT(-2.46 36.84)", "formato": "wkt"})
# 2) with coordinates echoed
r2 = post("c01_getelev_withcoord", "getElevation", {"geom": "POINT(-2.46 36.84)", "formato": "wkt", "withCoord": True})
# 3) GeoJSON fails with HTTP 200 + error body (service limitation)
r3 = post("c01_getelev_geojson", "getElevation", {"geom": {"type": "Point", "coordinates": [-2.46, 36.84]}, "formato": "geojson"})
# 4) batch of 50 points
pts = "MULTIPOINT(" + ", ".join(f"{-2.5 + i * 0.001:.4f} {36.84 + i * 0.001:.4f}" for i in range(50)) + ")"
r4 = post("c01_getelev_50pts", "getElevation", {"geom": pts, "formato": "wkt"})
# 5) area statistics around Almería
r5 = post("c01_stats_bbox", "simplifiedStatistics", {"bbox": [-2.47, 36.83, -2.45, 36.85]})
# 6) out-of-coverage control point (0,0)
r6 = post("c01_getelev_out_of_coverage", "getElevation", {"geom": "POINT(0 0)", "formato": "wkt"})
# 7) USGS EPQS contrast: US-only service, does not cover Spain
r7 = fetch("c01_epqs_contrast", "https://epqs.nationalmap.gov/v1/json",
           params={"x": "-2.46", "y": "36.84", "wkid": "4326", "units": "Meters", "includeDate": "false"}, timeout=30)
print_result(r7)
results.append(compact(r7, keep_meta=True))

summary = {
    "case": 1,
    "title": "Elevación de una coordenada de Almería",
    "classification": "VERIFIED",
    "verdict": "api-processes getElevation (MDT05) responde síncrono en una petición POST con WKT; ~1,4-2,5 s. GeoJSON falla (limitación del servicio).",
    "key_results": {
        "elevation_m": (r1.get("json_data") or {}).get("values", [None])[0],
        "withcoord": (r2.get("json_data") or {}).get("values"),
        "geojson_http200_error": r3.get("ok") and "InvalidParameterValue" in (r3.get("text_snippet") or ""),
        "geojson_body": r3.get("text_snippet"),
        "batch50_first": (r4.get("json_data") or {}).get("values", [])[:3],
        "stats": (r5.get("json_data") or {}).get("values"),
        "out_of_coverage": (r6.get("json_data") or {}).get("values"),
        "epqs_http": r7.get("http"),
        "epqs_body": r7.get("text_snippet"),
    },
    "requests": results,
}
print("saved:", save_json("case01_results", summary))
