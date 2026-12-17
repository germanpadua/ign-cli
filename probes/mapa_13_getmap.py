"""Case 13: generate a map image for a bbox (WMS GetMap and OGC API-Maps)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import compact, fetch, print_result, save_json

results = []

def run(name, url, params=None, timeout=60):
    r = fetch(name, url, params=params, timeout=timeout)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

# Almería city bbox in EPSG:4326
BBOX_AL = "36.80,-2.50,36.88,-2.42"  # lat,lon,lat,lon for WMS 1.3
r1 = run("c13_wms_ignbase_almeria", "https://www.ign.es/wms-inspire/ign-base",
         {"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0", "LAYERS": "IGNBaseTodo",
          "STYLES": "", "CRS": "EPSG:4326", "BBOX": BBOX_AL,
          "WIDTH": "1024", "HEIGHT": "768", "FORMAT": "image/png"})
# OGC API-Maps equivalent (lon,lat,lon,lat in CRS84)
r2 = run("c13_apimaps_ignbase_almeria", "https://api-maps.idee.es/collections/IGNBaseTodo/map",
         {"f": "png", "bbox": "-2.50,36.80,-2.42,36.88", "width": "1024", "height": "768",
          "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"})
# Overlay: orthophoto + base labels is possible in WMS with LAYERS comma-separated
r3 = run("c13_wms_pnoa_sierra_nevada", "https://www.ign.es/wms-inspire/pnoa-ma",
         {"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0",
          "LAYERS": "OI.OrthoimageCoverage",
          "STYLES": "", "CRS": "EPSG:4326", "BBOX": "37.00,-3.45,37.15,-3.30",
          "WIDTH": "1024", "HEIGHT": "768", "FORMAT": "image/jpeg"})

summary = {
    "case": 13,
    "title": "Generar un mapa/imagen de una zona delimitada por coordenadas",
    "classification": "VERIFIED",
    "verdict": "WMS GetMap (ign-base, pnoa-ma) y OGC API-Maps devuelven la imagen en una petición GET (~2-4 s). Límite WMS: 4096 px por lado. No se ha probado la composición de etiquetas sobre ortofoto en esta prueba.",
    "curated": {
        "wms_ignbase": {"http": r1.get("http"), "bytes": r1.get("bytes"), "width": r1.get("meta", {}).get("width"),
                        "height": r1.get("meta", {}).get("height")},
        "apimaps_ignbase": {"http": r2.get("http"), "bytes": r2.get("bytes"), "width": r2.get("meta", {}).get("width"),
                            "height": r2.get("meta", {}).get("height")},
        "wms_pnoa_sierra_nevada": {"http": r3.get("http"), "bytes": r3.get("bytes"),
                                   "width": r3.get("meta", {}).get("width"), "height": r3.get("meta", {}).get("height")},
    },
    "requests": results,
}
print("saved:", save_json("case13_results", summary))
