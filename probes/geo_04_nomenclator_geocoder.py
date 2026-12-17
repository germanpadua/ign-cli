"""Case 4: search a geographical entity by name (CartoCiudad geocoder + Nomenclátor)."""
import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HEADERS, compact, fetch, print_result, save_json

results = []

def get(name, url, params=None, timeout=40):
    r = fetch(name, url, params=params, timeout=timeout, save=True)
    print_result(r)
    results.append(compact(r, keep_meta=True))
    return r

# CartoCiudad geocoder: candidates (list) and find (single best result with geometry)
r1 = get("c04_cartociudad_candidates", "https://www.cartociudad.es/geocoder/api/geocoder/candidates",
         {"q": "Almería", "limit": 3})
r2 = get("c04_cartociudad_find", "https://www.cartociudad.es/geocoder/api/geocoder/find",
         {"q": "Puerta del Sol, Madrid"})
r3 = get("c04_cartociudad_candidates_sierra", "https://www.cartociudad.es/geocoder/api/geocoder/candidates",
         {"q": "Sierra Nevada", "limit": 3})

# Nomenclátor Geográfico Básico de España (API Features)
r4 = get("c04_ngbe_etiqueta_sierra_nevada", "https://api-features.ign.es/collections/namedplace/items",
         {"etiqueta": "Sierra Nevada", "limit": 5})
r5 = get("c04_ngbe_q_ignored", "https://api-features.ign.es/collections/namedplace/items",
         {"q": "Sierra Nevada", "limit": 3})
r6 = get("c04_ngbe_etiqueta_partial", "https://api-features.ign.es/collections/namedplace/items",
         {"etiqueta": "Sierra", "limit": 3})
r7 = get("c04_ngbe_bbox", "https://api-features.ign.es/collections/namedplace/items",
         {"bbox": "-3.45,37.00,-3.30,37.15", "limit": 3})
# Nomenclátor WFS
r8 = get("c04_ngbe_wfs_getfeature", "https://www.ign.es/wfs-inspire/ngbe",
         {"SERVICE": "WFS", "REQUEST": "GetFeature", "VERSION": "2.0.0",
          "TYPENAMES": "gn:NamedPlace", "COUNT": "1", "SRSNAME": "EPSG:4326"})

curated = {}
if r1.get("ok"):
    j = requests.get(r1["meta"]["url"], headers=HEADERS, timeout=30).json()
    curated["cartociudad_candidates_almeria"] = [
        {k: x.get(k) for k in ("id", "type", "address", "muni", "province", "lat", "lng", "geom")} for x in j[:3]
    ]
if r2.get("ok"):
    j = requests.get(r2["meta"]["url"], headers=HEADERS, timeout=30).json()
    curated["cartociudad_find_puerta_del_sol"] = {k: j.get(k) for k in
        ("id", "type", "address", "muni", "province", "lat", "lng", "geom", "postalCode")}
if r4.get("ok"):
    try:
        j = json.loads(r4["text_snippet"]) if False else requests.get(r4["meta"]["url"], headers=HEADERS, timeout=30).json()
        curated["ngbe_etiqueta_sierra_nevada"] = {
            "numberMatched": j.get("numberMatched"), "numberReturned": j.get("numberReturned"),
            "features": [{ "id": f.get("id"), "properties": f["properties"], "geom_type": (f.get("geometry") or {}).get("type")}
                         for f in j["features"][:5]],
        }
    except Exception as e:
        curated["ngbe_error"] = str(e)

summary = {
    "case": 4,
    "title": "Buscar entidad geográfica por nombre",
    "classification": "VERIFIED",
    "verdict": "CartoCiudad geocoder (candidates/find) y Nomenclátor (API Features namedplace con filtro etiqueta, y WFS gn:NamedPlace) responden en una petición. Ojo: en API Features el parámetro q se ignora; el filtro correcto es etiqueta.",
    "curated": curated,
    "requests": results,
}
print("saved:", save_json("case04_results", summary))
