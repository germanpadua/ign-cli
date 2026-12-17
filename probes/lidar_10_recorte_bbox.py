"""Case 10: can LiDAR be clipped to a bbox without downloading the full sheet?"""
import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, compact, fetch, print_result, save_json

results = []

# 1) Check catalogs for any LiDAR point-cloud coverage/clip process
cat_p = requests.get("https://api-processes.idee.es/processes", headers=HEADERS, timeout=30)
proc_ids = [p["id"] for p in cat_p.json().get("processes", [])]
cat_c = requests.get("https://api-coverages.idee.es/collections", headers=HEADERS, timeout=30)
cov_ids = [c["id"] for c in cat_c.json().get("collections", [])]
print("processes:", proc_ids)
print("coverages containing lidar:", [c for c in cov_ids if "lidar" in c.lower()])

# 2) WCS MDS (LiDAR-derived surface raster) clipped to a small bbox in Madrid
WCS_MDS = "https://wcs-mds.idee.es/mds"
r1 = fetch("c10_wcs_mds_caps", WCS_MDS,
           params={"SERVICE": "WCS", "REQUEST": "GetCapabilities", "VERSION": "2.0.1"}, timeout=30)
print_result(r1); results.append(compact(r1, keep_meta=True))
r2 = fetch("c10_wcs_mds_describe", WCS_MDS,
           params={"SERVICE": "WCS", "REQUEST": "DescribeCoverage", "VERSION": "2.0.1", "coverageId": "mds05"},
           timeout=30)
print_result(r2); results.append(compact(r2, keep_meta=True))
sub = [("SERVICE", "WCS"), ("REQUEST", "GetCoverage"), ("VERSION", "2.0.1"), ("coverageId", "mds05"),
       ("subset", "x(439800,440000)"), ("subset", "y(4474600,4474800)"), ("format", "image/tiff")]
r3 = fetch("c10_wcs_mds_getcov_200m", WCS_MDS, params=sub, timeout=40)
print_result(r3); results.append(compact(r3, keep_meta=True))

# 3) WCS MDT (terrain raster) same bbox for comparison
r4 = fetch("c10_wcs_mdt_getcov_200m", "https://servicios.idee.es/wcs-inspire/mdt",
           params=[("SERVICE", "WCS"), ("REQUEST", "GetCoverage"), ("VERSION", "2.0.1"),
                   ("coverageId", "Elevacion25830_5"), ("subset", "x(439800,440000)"),
                   ("subset", "y(4474600,4474800)"), ("format", "image/tiff")], timeout=40)
print_result(r4); results.append(compact(r4, keep_meta=True))

summary = {
    "case": 10,
    "title": "LiDAR recortado por bbox sin descargar la hoja completa",
    "classification": "UNAVAILABLE",
    "verdict": "No hay servicio de recorte de nube de puntos LiDAR por bbox: api-processes no tiene proceso LiDAR, api-coverages solo ofrece coberturas de elevación/inundación y el WCS de LiDAR es de rasters derivados (MDS/MDT), no de nubes de puntos. Alternativa parcial: seleccionar teselas LAZ de 1×1 km por coordenadas (caso 9) y usar WCS MDS/MDT para un ráster derivado recortado al bbox (verificado).",
    "curated": {
        "process_ids": proc_ids,
        "lidar_coverages": [c for c in cov_ids if "lidar" in c.lower()],
        "wcs_mds_getcov": {"http": r3.get("http"), "bytes": r3.get("bytes")},
        "wcs_mdt_getcov": {"http": r4.get("http"), "bytes": r4.get("bytes")},
    },
    "requests": results,
}
print("saved:", save_json("case10_results", summary))
