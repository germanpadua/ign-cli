"""Case 6: orthophoto of a Madrid area (WMS, WMTS, XYZ and OGC API-Maps)."""
import json
import math
import os
import re
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, compact, fetch, print_result, save_json

BBOX_LONLAT = "-3.72,40.40,-3.68,40.43"
results = []

def run(name, url, params=None, timeout=60):
    r = fetch(name, url, params=params, timeout=timeout)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

# WMS GetCapabilities + GetMap (max actuality PNOA)
r_caps = fetch("c06_pnoa_ma_wms_caps", "https://www.ign.es/wms-inspire/pnoa-ma",
               params={"SERVICE": "WMS", "REQUEST": "GetCapabilities", "VERSION": "1.3.0"}, timeout=30)
print_result(r_caps)
results.append(compact(r_caps))
r1 = run("c06_pnoa_ma_getmap_512", "https://www.ign.es/wms-inspire/pnoa-ma",
         {"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0", "LAYERS": "OI.OrthoimageCoverage",
          "STYLES": "", "CRS": "EPSG:4326", "BBOX": "40.40,-3.72,40.43,-3.68",
          "WIDTH": "512", "HEIGHT": "512", "FORMAT": "image/jpeg"})
# WMS limit: 5000x5000 rejected (>4096)
r2 = run("c06_pnoa_ma_getmap_5000", "https://www.ign.es/wms-inspire/pnoa-ma",
         {"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0", "LAYERS": "OI.OrthoimageCoverage",
          "STYLES": "", "CRS": "EPSG:4326", "BBOX": "40.40,-3.72,40.43,-3.68",
          "WIDTH": "5000", "HEIGHT": "5000", "FORMAT": "image/jpeg"})

# WMTS capabilities (parsed, not stored raw because >45 KB)
w = requests.get("https://www.ign.es/wmts/pnoa-ma",
                 params={"SERVICE": "WMTS", "REQUEST": "GetCapabilities", "VERSION": "1.0.0"},
                 headers=HEADERS, timeout=30)
wmts_caps = {
    "name": "c06_pnoa_ma_wmts_caps", "http": w.status_code, "bytes": len(w.content),
    "url": w.url, "content_type": w.headers.get("Content-Type"),
    "layers": re.findall(r"<ows:Identifier>([^<]+)</ows:Identifier>", w.text)[:20],
    "tile_matrix_sets": re.findall(r"<TileMatrixSet>([^<]+)</TileMatrixSet>", w.text)[:12],
    "formats": list(dict.fromkeys(re.findall(r"<Format>([^<]+)</Format>", w.text)))[:6],
}
print(json.dumps(wmts_caps, ensure_ascii=False))
results.append(wmts_caps)

# WMTS GetTile for Madrid z=14 (GoogleMapsCompatible: row grows south -> row = y)
z = 14
n = 2 ** z
lon, lat = -3.7038, 40.4168
tx = int((lon + 180) / 360 * n)
ty = int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n)
r3 = run("c06_pnoa_ma_wmts_tile_z14", "https://www.ign.es/wmts/pnoa-ma",
         {"SERVICE": "WMTS", "REQUEST": "GetTile", "VERSION": "1.0.0", "LAYER": "OI.OrthoimageCoverage",
          "STYLE": "default", "FORMAT": "image/jpeg", "TILEMATRIXSET": "GoogleMapsCompatible",
          "TILEMATRIX": str(z), "TILEROW": str(ty), "TILECOL": str(tx)})
# XYZ raster tiles (TMS, y flipped)
r4 = run("c06_pnoa_ma_xyz_tile", f"https://tms-pnoa-ma.idee.es/1.0.0/pnoa-ma/{z}/{tx}/{n - 1 - ty}.jpeg")

# OGC API-Maps (OGC API Maps)
r5 = run("c06_apimaps_ortho_512", "https://api-maps.idee.es/collections/OI.OrthoimageCoverage/map",
         {"f": "png", "bbox": BBOX_LONLAT, "width": "512", "height": "512",
          "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"})
# API-Maps limit: 5000x5000
r6 = fetch("c06_apimaps_ortho_5000", "https://api-maps.idee.es/collections/OI.OrthoimageCoverage/map",
           params={"f": "png", "bbox": BBOX_LONLAT, "width": "5000", "height": "5000",
                   "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}, timeout=30)
print_result(r6)
results.append(compact(r6, keep_meta=True))

summary = {
    "case": 6,
    "title": "Ortofoto de zona de Madrid",
    "classification": "VERIFIED",
    "verdict": "WMS GetMap, WMTS GetTile, XYZ y OGC API-Maps devuelven imagen en una petición. WMS limita WIDTH/HEIGHT a 4096; API-Maps devuelve HTTP 500 si se pide 5000x5000.",
    "curated": {
        "wms_layer": "OI.OrthoimageCoverage",
        "wms_getmap": {"http": r1.get("http"), "bytes": r1.get("bytes"), "dims": r1.get("meta", {}).get("width"), "height": r1.get("meta", {}).get("height")},
        "wms_limit_5000": {"http": r2.get("http"), "content_type": r2.get("content_type"), "error": r2.get("text_snippet")},
        "wmts_tile_z14": {"http": r3.get("http"), "bytes": r3.get("bytes")},
        "xyz_tile_z14": {"http": r4.get("http"), "bytes": r4.get("bytes"), "url": r4.get("requested_url")},
        "apimaps_512": {"http": r5.get("http"), "bytes": r5.get("bytes"), "dims": r5.get("meta", {}).get("width")},
        "apimaps_limit_5000": {"http": r6.get("http"), "content_type": r6.get("content_type"), "body": r6.get("body_preview")},
        "wmts_caps": wmts_caps,
    },
    "requests": results,
}
print("saved:", save_json("case06_results", summary))
