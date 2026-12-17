"""Sonda 11: GetCapabilities de todos los servicios WMS/WFS/WCS/WMTS/CSW de IGN, CNIG e IDEE.

Guarda resumen (status, bytes, título, nº capas, nombres) en samples/api_11_capabilities_summary.json
"""
import sys, os, json, re, urllib.request, urllib.error, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, SAMPLES

def fetch(url, maxb=3_000_000):
    rq = urllib.request.Request(url)
    rq.add_header("User-Agent", UA)
    t0 = time.time()
    try:
        with urllib.request.urlopen(rq, timeout=90) as r:
            b = r.read(maxb)
            return {"status": r.status, "bytes": len(b), "ms": int((time.time()-t0)*1000),
                    "ct": r.headers.get("Content-Type"), "text": b.decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        b = e.read(3000)
        return {"status": e.code, "bytes": 0, "ms": int((time.time()-t0)*1000),
                "ct": None, "text": b.decode("utf-8", "replace"), "error": e.reason}
    except Exception as e:
        return {"status": None, "bytes": 0, "ms": int((time.time()-t0)*1000), "error": str(e), "text": ""}

SERVICES = [
 # WMS
 ("WMS", "https://www.ign.es/wms-inspire/ign-base"),
 ("WMS", "https://servicios.idee.es/wms-inspire/mdt"),
 ("WMS", "https://servicios.idee.es/wms-inspire/hidrografia"),
 ("WMS", "https://servicios.idee.es/wms-inspire/transportes"),
 ("WMS", "https://servicios.idee.es/wms-inspire/ocupacion-suelo"),
 ("WMS", "https://servicios.idee.es/wms-inspire/ocupacion-suelo-historico"),
 ("WMS", "https://www.ign.es/wms-inspire/pnoa-ma"),
 ("WMS", "https://www.ign.es/wms/pnoa-historico"),
 ("WMS", "https://wms-pnoa.idee.es/pnoa-provisionales"),
 ("WMS", "https://www.ign.es/wms-inspire/ngbe"),
 ("WMS", "https://www.ign.es/wms-inspire/unidades-administrativas"),
 ("WMS", "https://www.ign.es/wms-inspire/redes-geodesicas"),
 ("WMS", "https://www.ign.es/wms-inspire/mapa-raster"),
 ("WMS", "https://www.ign.es/wms-inspire/cuadriculas"),
 ("WMS", "https://www.ign.es/wms-inspire/camino-santiago"),
 ("WMS", "https://www.ign.es/wms-inspire/geofisica"),
 ("WMS", "https://www.ign.es/wms/minutas-cartograficas"),
 ("WMS", "https://www.ign.es/wms/hojas-kilometricas"),
 ("WMS", "https://www.ign.es/wms/primera-edicion-mtn"),
 ("WMS", "https://wms-fototeca.idee.es/fototeca"),
 ("WMS", "https://wms-pendientes.idee.es/pendientes"),
 ("WMS", "https://wms-satelites-historicos.idee.es/satelites-historicos"),
 ("WMS", "https://wms-volcanologia.ign.es/volcanologia"),
 ("WMS", "https://www.cartociudad.es/wms-inspire/direcciones-ccpp"),
 # WFS
 ("WFS", "https://www.ign.es/wfs-inspire/ngbe"),
 ("WFS", "https://www.ign.es/wfs-inspire/unidades-administrativas"),
 ("WFS", "https://www.ign.es/wfs/redes-geodesicas"),
 ("WFS", "https://servicios.idee.es/wfs-inspire/hidrografia"),
 ("WFS", "https://servicios.idee.es/wfs-inspire/transportes"),
 ("WFS", "https://servicios.idee.es/wfs-inspire/ocupacion-suelo"),
 ("WFS", "https://www.cartociudad.es/wfs-inspire/direcciones"),
 # WCS
 ("WCS", "https://servicios.idee.es/wcs-inspire/mdt"),
 ("WCS", "https://wcs-mds.idee.es/mds"),
 ("WCS", "https://wcs-pendientes.idee.es/pendientes"),
 # WMTS
 ("WMTS", "https://www.ign.es/wmts/ign-base"),
 ("WMTS", "https://www.ign.es/wmts/mapa-raster"),
 ("WMTS", "https://servicios.idee.es/wmts/mdt"),
 ("WMTS", "https://servicios.idee.es/wmts/ocupacion-suelo"),
 ("WMTS", "https://www.ign.es/wmts/pnoa-ma"),
 ("WMTS", "https://www.ign.es/wmts/minutas-cartograficas"),
 ("WMTS", "https://www.ign.es/wmts/planos"),
 ("WMTS", "https://www.ign.es/wmts/primera-edicion-mtn"),
 ("WMTS", "https://wmts-mapa-lidar.idee.es/lidar"),
]

def params(fam):
    if fam == "WMTS":
        return "SERVICE=WMTS&REQUEST=GetCapabilities&VERSION=1.0.0"
    if fam == "WCS":
        return "SERVICE=WCS&REQUEST=GetCapabilities&VERSION=2.0.1"
    if fam == "WFS":
        return "SERVICE=WFS&REQUEST=GetCapabilities&VERSION=2.0.0"
    return "SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0"

out = []
for fam, base in SERVICES:
    url = base + "?" + params(fam)
    r = fetch(url)
    t = r.get("text") or ""
    rec = {"familia": fam, "base": base, "url": url, "status": r.get("status"),
           "bytes": r.get("bytes"), "ms": r.get("ms"), "ct": r.get("ct"),
           "error": r.get("error")}
    m = re.search(r"<ows:Title>(.*?)</ows:Title>|<Title>(.*?)</Title>", t, re.S)
    rec["title"] = (m.group(1) or m.group(2)).strip()[:200] if m else None
    m = re.search(r"<ows:Abstract>(.*?)</ows:Abstract>", t, re.S)
    rec["abstract"] = m.group(1).strip()[:300] if m else None
    if fam == "WMS":
        rec["n_layers"] = len(re.findall(r"<Layer>", t))
        rec["layers"] = re.findall(r"<Name>([^<]+)</Name>", t)[:60]
        rec["crs"] = sorted(set(re.findall(r"<CRS>([^<]+)</CRS>", t)))[:20]
    elif fam == "WMTS":
        rec["layers"] = re.findall(r"<ows:Identifier>([^<]+)</ows:Identifier>", t)[:40]
        rec["tilematrixsets"] = sorted(set(re.findall(r"<TileMatrixSet>([^<]+)</TileMatrixSet>", t)))[:10]
    elif fam == "WFS":
        rec["featuretypes"] = re.findall(r"<Name>([^<]+)</Name>", t)[:40]
    elif fam == "WCS":
        rec["coverages"] = sorted(set(re.findall(r"<wcs:CoverageId>([^<]+)</wcs:CoverageId>", t)
                                      + re.findall(r"<CoverageId>([^<]+)</CoverageId>", t)))[:40]
    print("=" * 70)
    print(f"{fam} {rec['status']} {rec['bytes']}B {rec['ms']}ms {base}")
    print("   title:", rec["title"])
    print("   keys:", {k: (v[:5] if isinstance(v, list) else v) for k, v in rec.items()
                       if k in ("n_layers", "layers", "featuretypes", "coverages", "tilematrixsets", "error")})
    out.append(rec)
    time.sleep(0.8)

json.dump(out, open(os.path.join(SAMPLES, "api_11_capabilities_summary.json"), "w"), ensure_ascii=False, indent=2)
print("TOTAL", len(out), "OK:", sum(1 for x in out if x["status"] == 200))
