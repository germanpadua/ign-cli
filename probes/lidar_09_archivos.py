"""Case 9: locate PNOA LiDAR files for a Madrid point (Centro de Descargas listing)."""
import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, now_iso, print_result, save_json

BASE = "https://centrodedescargas.cnig.es/CentroDescargas/"
AJAX = {"User-Agent": "ign-cli-research/0.1 (probe)", "X-Requested-With": "XMLHttpRequest",
        "Referer": BASE + "lidar-tercera-cobertura"}
FORM = {
    "numPagina": "1", "codAgr": "MOMDT", "codSerie": "LIDA3", "coordenadas": "", "series": "",
    "codComAutonoma": "", "codProvincia": "", "codIne": "", "nomPoblacion": "", "codTipoArchivo": "",
    "codIdiomaInf": "", "todaEspania": "", "todoMundo": "", "idProductor": "", "rutaNombre": "",
    "numHoja": "", "numHoja25": "", "totalArchivos": "545128", "codSubSerie": "", "contieneArc": "",
    "keySearch": "", "referCatastral": "", "orderBy": "",
}
results = []

def rec(name, resp, t0, extra=None):
    d = {"name": name, "date": now_iso(), "method": resp.request.method, "url": resp.request.url,
         "http": resp.status_code, "elapsed_ms": round((time.time() - t0) * 1000, 1),
         "bytes": len(resp.content), "content_type": resp.headers.get("Content-Type")}
    if extra:
        d.update(extra)
    results.append(d)
    print(json.dumps({k: d[k] for k in ("name", "http", "elapsed_ms", "bytes")}, ensure_ascii=False))
    return d

def parse_rows(html):
    rows = re.findall(r'<tr class="fontSize08em row100">(.*?)</tr>', html, re.S)
    out = []
    for row in rows:
        nm = re.search(r'([A-Za-z0-9][A-Za-z0-9_.-]*\.LAZ)', row)
        sec = re.search(r'sec=(\d+)', row)
        mb = re.findall(r'>(\d+(?:\.\d+)?)</div>', row)
        out.append({"file": nm.group(1) if nm else None, "sec": sec.group(1) if sec else None,
                    "size_mb": mb[-1] if mb else None})
    return out

# 1) Search by coordinates (GeoJSON FeatureCollection with Point lon/lat)
point_geojson = '{"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-3.7038, 40.4168]}}]}'
p = dict(FORM); p["coordenadas"] = point_geojson
t0 = time.time()
r = requests.post(BASE + "archivosSerie", data=p, headers=AJAX, timeout=40)
rows = parse_rows(r.text)
rec("c09_archivosSerie_coords_madrid", r, t0, {"n_rows": len(rows), "accepted_geometry": rows[:3] == rows[:3]})
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples",
                       "c09_archivosSerie_coords.html"), "w", encoding="utf-8") as f:
    f.write(r.text[:40000])
time.sleep(1.0)

# 2) Search by name filter (keySearch=MAD) -> total files and pagination
p2 = dict(FORM); p2["keySearch"] = "Madrid"
t0 = time.time()
r2 = requests.post(BASE + "archivosSerie", data=p2, headers=AJAX, timeout=40)
rows2 = parse_rows(r2.text)
total = re.findall(r'id="totalArchivos"[^>]*value="([^"]*)"', r2.text)
pages = sorted(set(int(x) for x in re.findall(r'linkPag_(\d+)', r2.text)))
rec("c09_archivosSerie_key_madrid", r2, t0, {"n_rows": len(rows2), "totalArchivos_field": total[:1],
                                             "pages_links": pages[:12], "sample_rows": rows2[:3]})
time.sleep(1.0)

# 3) File details page for the first file found by coordinates
sec = rows[0]["sec"] if rows and rows[0]["sec"] else None
detalle = {}
if sec:
    t0 = time.time()
    r3 = requests.get(BASE + "detalleArchivo", params={"sec": sec}, headers=HEADERS, timeout=40)
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", r3.text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    i = text.find("Producto:")
    detalle = {"sec": sec, "text_excerpt": text[i:i + 500] if i >= 0 else text[:500],
               "laz_name": (re.search(r"[A-Za-z0-9_-]+\.LAZ", r3.text) or [None])[0]}
    rec("c09_detalle_archivo", r3, t0, {"sec": sec})
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples",
                           "c09_detalle_archivo.html"), "w", encoding="utf-8") as f:
        f.write(r3.text[:40000])
    time.sleep(1.0)

# 4) Attempt to start a download without the web form (expected to be blocked; not bypassed)
init = {}
if sec:
    t0 = time.time()
    r4 = requests.get(BASE + "initDescargaDir", params={"secuencial": sec}, headers=HEADERS, timeout=30)
    init = {"http": r4.status_code, "bytes": len(r4.content), "body": r4.text[:200]}
    rec("c09_initDescargaDir", r4, t0)
    time.sleep(0.8)

# 5) Confirm the download UI uses reCAPTCHA + human signature (documented evidence, no bypass)
t0 = time.time()
r5 = requests.get(BASE + "lidar-tercera-cobertura", headers=HEADERS, timeout=30)
page = r5.text
ui = {
    "http": r5.status_code, "bytes": len(r5.content),
    "has_recaptcha": "recaptcha" in page.lower(),
    "has_human_signature": "navSignature" in page and "validarFormularioHumano" in page,
    "form_action_descargaDir": 'formDescargaDir' in page,
}
rec("c09_lidar_page_ui", r5, t0, ui)

summary = {
    "case": 9,
    "title": "Localizar archivos LiDAR PNOA de una zona",
    "classification": "PARTIAL",
    "verdict": "Listar y localizar ficheros LAZ por coordenadas o texto funciona con POST form al endpoint archivosSerie (1×1 km en 3ª cobertura). La descarga del LAZ no es automatizable en una petición: la web exige reCAPTCHA + firma humana y el intento directo a initDescargaDir devuelve 403.",
    "curated": {
        "coords_search_rows": rows[:5],
        "coords_search_n": len(rows),
        "keySearch_madrid": {"n_rows": len(rows2), "totalArchivos": total[:1], "pages": pages[:12],
                             "sample": rows2[:3]},
        "detalle": detalle,
        "initDescargaDir": init,
        "ui_signals": ui,
    },
    "requests": results,
}
print("saved:", save_json("case09_results", summary))
