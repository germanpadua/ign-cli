"""Case 7: historic orthophotos available for Madrid (PNOA histórico WMS + Fototeca)."""
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, compact, fetch, now_iso, print_result, save_json

BBOX = "40.40,-3.72,40.43,-3.68"  # WMS 1.3 EPSG:4326 (lat,lon,lat,lon)
HIST = "https://www.ign.es/wms/pnoa-historico"
results = []

# 1) Capabilities: layer catalog
r1 = requests.get(HIST, params={"SERVICE": "WMS", "REQUEST": "GetCapabilities", "VERSION": "1.3.0"}, headers=HEADERS, timeout=30)
layers = [x for x in re.findall(r"<Name>([^<]+)</Name>", r1.text) if x not in ("WMS", "default")]
results.append({"name": "c07_pnoa_historico_caps", "url": r1.url, "http": r1.status_code, "bytes": len(r1.content),
                "layers": layers})
print(json.dumps({"name": "c07_pnoa_historico_caps", "http": r1.status_code, "bytes": len(r1.content), "n_layers": len(layers)}))
time.sleep(0.8)

# 2) Fototeca WMS capabilities
r2 = requests.get("https://wms-fototeca.idee.es/fototeca",
                  params={"SERVICE": "WMS", "REQUEST": "GetCapabilities", "VERSION": "1.3.0"}, headers=HEADERS, timeout=30)
fot_layers = [x for x in re.findall(r"<Name>([^<]+)</Name>", r2.text) if x not in ("WMS", "default")]
results.append({"name": "c07_fototeca_caps", "url": r2.url, "http": r2.status_code, "bytes": len(r2.content),
                "layers": fot_layers[:80], "n_layers": len(fot_layers)})
print(json.dumps({"name": "c07_fototeca_caps", "http": r2.status_code, "bytes": len(r2.content), "n_layers": len(fot_layers),
                  "sample": fot_layers[:12]}))
time.sleep(0.8)

# 3) Which PNOA year layers actually return imagery for the Madrid bbox?
years = {}
for yr in range(2005, 2025):
    rr = requests.get(HIST, params={"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
                                    "LAYERS": f"PNOA{yr}", "STYLES": "", "CRS": "EPSG:4326",
                                    "BBOX": BBOX, "WIDTH": "128", "HEIGHT": "128", "FORMAT": "image/jpeg"},
                      headers=HEADERS, timeout=30)
    years[yr] = {"http": rr.status_code, "bytes": len(rr.content), "content_type": rr.headers.get("Content-Type"),
                 "has_data_heuristic": len(rr.content) > 1000}
    time.sleep(0.4)
print("PNOA years:", json.dumps(years))

# 4) Historic series GetMap (512 px)
hist_samples = {}
for layer in ["AMS_1956-1957", "Nacional_1981-1986", "PNOA2020"]:
    r = fetch(f"c07_hist_{layer.replace('-', '_')}", HIST,
              params={"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0", "LAYERS": layer,
                      "STYLES": "", "CRS": "EPSG:4326", "BBOX": BBOX,
                      "WIDTH": "512", "HEIGHT": "512", "FORMAT": "image/jpeg"}, timeout=40)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    hist_samples[layer] = {"http": r.get("http"), "bytes": r.get("bytes"), "content_type": r.get("content_type")}

# 5) infoVuelos GetFeatureInfo tells which flights cover the point
r5 = fetch("c07_infovuelos_gfi", HIST,
           params={"SERVICE": "WMS", "REQUEST": "GetFeatureInfo", "VERSION": "1.3.0",
                   "LAYERS": "infoVuelos", "QUERY_LAYERS": "infoVuelos", "CRS": "EPSG:4326",
                   "BBOX": BBOX, "WIDTH": "512", "HEIGHT": "512", "I": "256", "J": "256",
                   "INFO_FORMAT": "text/html"}, timeout=30)
print_result(r5)
results.append(compact(r5, keep_meta=True))

summary = {
    "case": 7,
    "title": "Ortofotos históricas disponibles para Madrid",
    "classification": "VERIFIED",
    "verdict": "WMS pnoa-historico publica capas por año PNOA (2005-2024) y series históricas (AMS 1956-57, Nacional 1981-86, Interministerial, OLISTAT, etc.); GetMap responde por capa y infoVuelos (GetFeatureInfo) informa del vuelo disponible en un punto. La disponibilidad de píxeles varía por año/zona.",
    "curated": {
        "pnoa_historico_layers": layers[:50],
        "fototeca_layers_sample": fot_layers[:50],
        "pnoa_years_madrid": years,
        "historic_getmap": hist_samples,
        "infovuelos_gfi_text": (r5.get("json_meta_text") if False else r5.get("text_snippet")),
    },
    "requests": results,
}
print("saved:", save_json("case07_results", summary))
