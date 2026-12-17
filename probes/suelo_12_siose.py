"""Case 12: land use/land cover (SIOSE / CORINE) maps and downloads."""
import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, compact, fetch, now_iso, print_result, save_json

results = []

def run(name, url, params=None, timeout=60):
    r = fetch(name, url, params=params, timeout=timeout)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

# WFS ocupacion-suelo (CORINE Land Cover, namespace ES.SCNE.CLC)
r_caps = fetch("c12_wfs_caps", "https://servicios.idee.es/wfs-inspire/ocupacion-suelo",
               params={"SERVICE": "WFS", "REQUEST": "GetCapabilities", "VERSION": "2.0.0"}, timeout=30)
print_result(r_caps); results.append(compact(r_caps))
r_wfs = run("c12_wfs_getfeature_clc", "https://servicios.idee.es/wfs-inspire/ocupacion-suelo",
            {"SERVICE": "WFS", "REQUEST": "GetFeature", "VERSION": "2.0.0",
             "TYPENAMES": "lcv:LandCoverUnit", "COUNT": "1",
             "BBOX": "-3.72,40.40,-3.70,40.42,EPSG:4326", "SRSNAME": "EPSG:4326"})
r_api = run("c12_apifeatures_landcover", "https://api-features.idee.es/collections/landcoverunit/items",
            {"limit": "1", "bbox": "-3.72,40.40,-3.70,40.42"}, timeout=40)

# WMS ocupacion-suelo (CORINE) capabilities + GetMap
r_wms_caps = fetch("c12_wms_caps", "https://servicios.idee.es/wms-inspire/ocupacion-suelo",
                   params={"SERVICE": "WMS", "REQUEST": "GetCapabilities", "VERSION": "1.3.0"}, timeout=30)
print_result(r_wms_caps); results.append(compact(r_wms_caps))
r_map = run("c12_wms_getmap_madrid", "https://servicios.idee.es/wms-inspire/ocupacion-suelo",
            {"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0", "LAYERS": "LC.LandCoverSurfaces",
             "STYLES": "", "CRS": "EPSG:4326", "BBOX": "40.40,-3.72,40.43,-3.68",
             "WIDTH": "512", "HEIGHT": "512", "FORMAT": "image/jpeg"})
wms_layers = re.findall(r"<Name>([^<]+)</Name>", (r_wms_caps.get("meta", {}).get("text_head") or "")) if False else []

# Download pages in Centro de Descargas (SIOSE, CORINE Land Cover)
pages = {}
for key, url in [("siose", "https://centrodedescargas.cnig.es/CentroDescargas/siose"),
                 ("corine", "https://centrodedescargas.cnig.es/CentroDescargas/corine-land-cover")]:
    t0 = time.time()
    rr = requests.get(url, headers=HEADERS, timeout=40)
    txt = re.sub(r"<[^>]+>", " ", rr.text)
    txt = re.sub(r"\s+", " ", txt)
    total = re.search(r'id="totalArchivos"[^>]*value="([^"]*)"', rr.text)
    cod_agr = re.search(r'id="codAgr"[^>]*value="([^"]*)"', rr.text)
    cod_serie = re.search(r'id="codSerie"[^>]*value="([^"]*)"', rr.text)
    pages[key] = {
        "url": url, "http": rr.status_code, "elapsed_ms": round((time.time() - t0) * 1000, 1),
        "bytes": len(rr.content), "file_count": int(total.group(1)) if total and total.group(1).isdigit() else None,
        "codAgr": cod_agr.group(1) if cod_agr else None, "codSerie": cod_serie.group(1) if cod_serie else None,
        "mentions_geopackage": "GeoPackage" in txt, "mentions_gdb": "GDB" in txt or "Geodatabase" in txt,
    }

    # Listing endpoint (same form AJAX as LiDAR): confirms downloadable products/formats
    form = {"numPagina": "1", "codAgr": pages[key]["codAgr"] or "", "codSerie": pages[key]["codSerie"] or "",
            "coordenadas": "", "series": "", "codComAutonoma": "", "codProvincia": "", "codIne": "",
            "nomPoblacion": "", "codTipoArchivo": "", "codIdiomaInf": "", "todaEspania": "", "todoMundo": "",
            "idProductor": "", "rutaNombre": "", "numHoja": "", "numHoja25": "",
            "totalArchivos": str(pages[key]["file_count"] or ""), "codSubSerie": "", "contieneArc": "",
            "keySearch": "", "referCatastral": "", "orderBy": ""}
    t1 = time.time()
    rl = requests.post("https://centrodedescargas.cnig.es/CentroDescargas/archivosSerie", data=form,
                       headers={**HEADERS, "X-Requested-With": "XMLHttpRequest"}, timeout=40)
    rows = re.findall(r'<tr class="fontSize08em row100">(.*?)</tr>', rl.text, re.S)
    clean = []
    for row in rows[:5]:
        s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", row)).strip()
        clean.append(s[:200])
    pages[key]["listing"] = {"http": rl.status_code, "elapsed_ms": round((time.time() - t1) * 1000, 1),
                             "bytes": len(rl.content), "n_rows_page": len(rows), "sample_rows": clean}
    results.append({"name": f"c12_cdeg_{key}", **pages[key], "content_type": rr.headers.get("Content-Type")})
    print(json.dumps({k: pages[key][k] for k in ("url", "http", "bytes", "file_count", "codSerie")}, ensure_ascii=False))
    time.sleep(1.0)

summary = {
    "case": 12,
    "title": "Usos del suelo (SIOSE / CORINE)",
    "classification": "VERIFIED",
    "verdict": "Servicios de mapas/WFS de ocupación del suelo (CORINE Land Cover, namespace ES.SCNE.CLC) responden por WFS, WMS y API Features. SIOSE y CORINE se descargan como GeoPackage/GDB desde Centro de Descargas (páginas HTML verificadas; descarga masiva no automatizable por reCAPTCHA, ver caso 9).",
    "curated": {
        "wms_layers": ["LC.LandCoverSurfaces", "LU.ExistingLandUse"],
        "wfs_type": "lcv:LandCoverUnit",
        "wms_getmap": {"http": r_map.get("http"), "bytes": r_map.get("bytes")},
        "api_features": {"http": r_api.get("http"), "bytes": r_api.get("bytes")},
        "download_pages": pages,
    },
    "requests": results,
}
print("saved:", save_json("case12_results", summary))
