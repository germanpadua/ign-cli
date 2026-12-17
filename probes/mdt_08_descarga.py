"""Case 8: locate and download a small MDT sample (WCS and API-Coverages)."""
import json
import os
import re
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, compact, fetch, print_result, save_json

WCS = "https://servicios.idee.es/wcs-inspire/mdt"
results = []

def run(name, url, params=None, timeout=60):
    r = fetch(name, url, params=params, timeout=timeout)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

# Capabilities + DescribeCoverage
r0 = run("c08_wcs_caps", WCS, {"SERVICE": "WCS", "REQUEST": "GetCapabilities", "VERSION": "2.0.1"}, timeout=30)
r1 = run("c08_wcs_describe_25", WCS, {"SERVICE": "WCS", "REQUEST": "DescribeCoverage", "VERSION": "2.0.1",
                                      "coverageId": "Elevacion25830_25"}, timeout=30)

# Small 200x200 m subset around Madrid centre (EPSG:25830)
sub = [("SERVICE", "WCS"), ("REQUEST", "GetCoverage"), ("VERSION", "2.0.1"),
       ("coverageId", "Elevacion25830_25"), ("subset", "x(439800,440000)"),
       ("subset", "y(4474600,4474800)"), ("format", "image/tiff")]
r2 = run("c08_wcs_getcov_25m_tiff", WCS, sub)
sub_png = [p for p in sub if not (p[0] == "format")] + [("format", "image/png")]
r3 = run("c08_wcs_getcov_25m_png", WCS, sub_png)

# 5 m coverage: 100 x 100 m sample
sub5 = [("SERVICE", "WCS"), ("REQUEST", "GetCoverage"), ("VERSION", "2.0.1"),
        ("coverageId", "Elevacion25830_5"), ("subset", "x(439800,439900)"),
        ("subset", "y(4474600,4474700)"), ("format", "image/tiff")]
r4 = run("c08_wcs_getcov_5m_tiff", WCS, sub5)

# Limit: oversized request -> MAXSIZE=4096 error
subbig = [("SERVICE", "WCS"), ("REQUEST", "GetCoverage"), ("VERSION", "2.0.1"),
          ("coverageId", "Elevacion25830_5"), ("subset", "x(430000,480000)"),
          ("subset", "y(4400000,4500000)"), ("format", "image/tiff")]
r5 = run("c08_wcs_limit_4096", WCS, subbig, timeout=40)

# API-Coverages equivalent: /coverage?bbox=... fails with 500 (buggy endpoint)
r6 = fetch("c08_apicoverages_bbox", "https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_25830_25_PB/coverage",
           params={"f": "json", "bbox": "439800,4474600,440000,4474800"}, timeout=30)
print_result(r6)
results.append(compact(r6, keep_meta=True))

summary = {
    "case": 8,
    "title": "Localizar y descargar una muestra pequeña de MDT",
    "classification": "VERIFIED",
    "verdict": "WCS 2.0.1 del IGN permite DescribeCoverage y GetCoverage por subset x/y en EPSG:25830; muestra de 200x200 m a 25 m en TIFF (584 B) o PNG (153 B), ~60 ms. Límite de salida 4096x4096 px (error explícito). API-Coverages /coverage con bbox devuelve HTTP 500.",
    "curated": {
        "wcs_coverage_ids": ["Elevacion25830_5", "Elevacion25830_25", "Elevacion25830_200", "Elevacion25830_500",
                             "Elevacion25830_1000", "Elevacion4258_5", "Elevacion4326_1000", "Elevacion4083_5"],
        "getcov_25m_tiff": {"http": r2.get("http"), "bytes": r2.get("bytes"), "dims": r2.get("meta", {})},
        "getcov_25m_png": {"http": r3.get("http"), "bytes": r3.get("bytes")},
        "getcov_5m_tiff": {"http": r4.get("http"), "bytes": r4.get("bytes")},
        "limit_error": r5.get("text_snippet"),
        "apicoverages_bbox": {"http": r6.get("http"), "content_type": r6.get("content_type"), "body": r6.get("text_snippet")},
    },
    "requests": results,
}
print("saved:", save_json("case08_results", summary))
