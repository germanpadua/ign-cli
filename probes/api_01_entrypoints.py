"""Sonda 01: puntos de entrada IDEE/IGN/CNIG y sus endpoints OGC API / conformance / collections."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import probe, show, save_json

PUNTOS = [
    "https://api-processes.idee.es",
    "https://api-features.ign.es",
    "https://api-maps.ign.es",
    "https://centrodedescargas.cnig.es",
    "https://www.idee.es",
    "https://datos.gob.es",
]
SUFIJOS = ["", "/", "/conformance", "/collections", "/api", "/openapi", "/v1",
           "/openapi.json", "/api-docs"]

res = []
for base in PUNTOS:
    print("=" * 70)
    print("BASE", base)
    for s in SUFIJOS:
        r = probe(base.rstrip("/") + s, want_body=True, max_body=20000)
        res.append(r)
        print(f"  {r.get('status')} | {r.get('size')}B | {r.get('ctype')} | {r['url']}")
        if r.get("body"):
            print("     ", r["body"].replace("\n", " ")[:350])

save_json("api_01_entrypoints_raw.json", res)
