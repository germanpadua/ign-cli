"""Sonda 14: ArcGIS REST de IGN (serviciosgis2, certiserviciosgis) y catálogo CNIG por serie."""
import sys, os, json, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def get(url, maxb=500000):
    rq = urllib.request.Request(url)
    rq.add_header("User-Agent", UA)
    t0 = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=60) as r:
            b = r.read(maxb)
            return {"url": url, "status": r.status, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                    "ct": r.headers.get("Content-Type"), "body": b}
    except urllib.error.HTTPError as e:
        return {"url": url, "status": e.code, "bytes": 0, "ms": int((time.time()-t0)*1000),
                "ct": None, "body": e.read(2000)}

URLS = [
 "https://serviciosgis2.ign.es/servicios/rest/services?f=json",
 "https://serviciosgis2.ign.es/servicios/rest/services/RedSismica?f=json",
 "https://serviciosgis2.ign.es/servicios/rest/services/RedSismica/terremotos_historicos/FeatureServer?f=json",
 "https://serviciosgis2.ign.es/servicios/rest/services/RedSismica/terremotos_historicos/FeatureServer/0?f=json",
 "https://serviciosgis2.ign.es/servicios/rest/services/RedSismica/terremotos_historicos/FeatureServer/0/query?where=1%3D1&outFields=*&resultRecordCount=2&f=json",
 "https://certiserviciosgis.ign.es/servicios/rest/services?f=json",
 "https://certiserviciosgis.ign.es/servicios/rest/services/signa?f=json",
 "https://certiserviciosgis.ign.es/servicios/rest/services/signa/08_redes_geodesicas/FeatureServer?f=json",
 "https://centrodedescargas.cnig.es/CentroDescargas/catalogo.do?Serie=LIDA3",
 "https://centrodedescargas.cnig.es/CentroDescargas/catalogo.do?Serie=MDT05",
]
out = []
for u in URLS:
    r = get(u)
    b = r.pop("body")
    txt = b[:1500].decode("utf-8", "replace").replace("\n", " ")
    print("=" * 70)
    print(f"{r['status']} | {r['bytes']}B | {r['ms']}ms | {r['ct']} | {u[:140]}")
    print("   ", txt[:600])
    r["head"] = txt[:600]
    out.append(r)
    time.sleep(0.8)
json.dump(out, open(os.path.join(SAMPLES, "api_14_arcgis_cnig_catalogo.json"), "w"), ensure_ascii=False, indent=2)
