"""Case 5: transform EPSG:4326 -> EPSG:25830 (official api-processes vs EPSG.io)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import compact, fetch, print_result, save_json

EXEC = "https://api-processes.idee.es/processes/coordinatesTransform/execution"
results = []

def post(name, inputs):
    r = fetch(name, EXEC, method="POST", json_body={"inputs": inputs}, timeout=60)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

r1 = post("c05_transform_4326_to_25830", {"points": [-2.46, 36.84], "source": 4326, "target": 25830})
r2 = post("c05_transform_25830_to_4326", {"points": [548147.764, 4077259.332], "source": 25830, "target": 4326})
# multiple points in one call (array of pairs) -> rejected
r3 = post("c05_transform_two_pairs", {"points": [[-2.46, 36.84], [-3.70, 40.42]], "source": 4326, "target": 25830})
# string form rejected
r4 = post("c05_transform_string", {"points": "-2.46,36.84", "source": 4326, "target": 25830})
# EPSG.io (unofficial): endpoint redirects to documentation, not an API
r5 = fetch("c05_epsg_io_trans", "https://epsg.io/trans",
           params={"x": "-2.46", "y": "36.84", "s_srs": "4326", "t_srs": "25830"}, timeout=30)
print_result(r5)
results.append(compact(r5, keep_meta=True))

summary = {
    "case": 5,
    "title": "Transformar EPSG:4326 a EPSG:25830",
    "classification": "VERIFIED",
    "verdict": "Existe servicio online oficial: POST api-processes/coordinatesTransform con points=[x,y] (array plano, un punto por petición), source/target numéricos. ~50 ms. En este entorno no hay pyproj instalado. epsg.io/trans redirige a /docs (no sirve como API).",
    "curated": {
        "result_4326_to_25830": r1.get("json_data"),
        "result_reverse": r2.get("json_data"),
        "two_pairs_rejected": r3.get("text_snippet", "")[:120],
        "string_rejected": r4.get("text_snippet", "")[:120],
        "epsg_io_final_url": r5.get("final_url"),
    },
    "requests": results,
}
print("saved:", save_json("case05_results", summary))
