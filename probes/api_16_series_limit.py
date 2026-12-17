"""Sonda 16: catalogo CNIG por serie, licencia IGN, límites de limit en API-Features."""
import sys, os, json, urllib.request, urllib.error, re, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def fetch(url, maxb=3000000):
    rq = urllib.request.Request(url)
    rq.add_header("User-Agent", UA)
    t0 = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=60) as r:
            b = r.read(maxb)
            return {"url": url, "status": r.status, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                    "ct": r.headers.get("Content-Type"), "body": b}
    except urllib.error.HTTPError as e:
        return {"url": url, "status": e.code, "bytes": 0, "ms": int((time.time()-t0)*1000), "ct": None, "body": e.read(800)}

SLUGS = [
 "https://centrodedescargas.cnig.es/CentroDescargas/mapas-topograficos-nacionales",
 "https://centrodedescargas.cnig.es/CentroDescargas/lidar-tercera-cobertura",
 "https://centrodedescargas.cnig.es/CentroDescargas/lidar-segunda-cobertura",
 "https://centrodedescargas.cnig.es/CentroDescargas/modelos-digitales-elevaciones",
 "https://centrodedescargas.cnig.es/CentroDescargas/ortofotos-pnoa",
 "https://centrodedescargas.cnig.es/CentroDescargas/catalogo.do?Serie=MTN50",
 "https://centrodedescargas.cnig.es/CentroDescargas/catalogo.do?Serie=PNOA",
 "https://centrodedescargas.cnig.es/CentroDescargas/catalogo.do?Serie=LIDA1",
 "https://centrodedescargas.cnig.es/CentroDescargas/catalogo.do?Serie=LIDA2",
 "http://www.ign.es/resources/licencia/Condiciones_licenciaUso_IGN.pdf",
 "https://api-features.ign.es/collections/administrativeunit/items?limit=100000",
]
out = []
for u in SLUGS:
    r = fetch(u)
    b = r.pop("body")
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", b.decode("utf-8", "replace")))
    rec = {"url": u, **{k: v for k, v in r.items() if k != "body"},
           "text_hint": txt[:200], "n_sec": len(set(re.findall(r"detalleArchivo\?sec=(\d+)", b.decode("utf-8", "replace"))))}
    print(f"{r['status']} | {r['bytes']}B | {r['ms']}ms | secs={rec['n_sec']} | {u[:130]}")
    print("   ", txt[:180])
    out.append(rec)
    time.sleep(0.8)
json.dump(out, open(os.path.join(SAMPLES, "api_16_series_limit.json"), "w"), ensure_ascii=False, indent=2)
