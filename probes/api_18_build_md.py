"""Sonda 18: genera docs/API_INVENTORY.md desde samples/api_inventory_servicios.json."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "samples", "api_inventory_servicios.json")
OUT = os.path.join(ROOT, "docs", "API_INVENTORY.md")

S = json.load(open(DATA, encoding="utf-8"))

FAM_LABEL = {
    "elevacion": "Elevación: altitud de puntos, perfiles y estadísticas (OGC API - Processes)",
    "mdt": "Modelos digitales del terreno (MDT) y pendientes",
    "mds": "Modelos digitales de superficies (MDS)",
    "lidar": "LiDAR PNOA (nubes de puntos y MDS LiDAR)",
    "ortofotos": "Ortofotos y fotografía aérea",
    "cartografia": "Cartografía topográfica (MTN25/MTN50), mapas base, históricos y teselas",
    "vectorial": "Límites administrativos, nomenclátor geográfico, poblaciones y vectores",
    "hidrografia": "Hidrografía (IGR)",
    "transporte": "Redes de transporte (IGR)",
    "usos_suelo": "Usos y coberturas del suelo (SIOSE, CORINE)",
    "direcciones": "Direcciones y códigos postales",
    "poblaciones": "Poblaciones (ArcGIS REST)",
    "geodesia": "Geodesia y redes de referencia",
    "coordenadas": "Transformación de coordenadas y unidades",
    "terremotos": "Terremotos y sismología",
    "volcanes": "Vigilancia volcánica",
    "metadatos": "Catálogos de metadatos (CSW) y catálogos nacionales",
    "descarga": "Centro de Descargas del CNIG y ATOM",
    "geocodificacion": "Geocodificación (CartoCiudad)",
    "energia": "Radiación solar sobre edificios",
    "fotogrametria": "Fotogrametría (búsqueda de fotogramas)",
    "rutas": "Rutas y ocio (Camino de Santiago)",
    "viz": "Visores y componentes (API CNIG Core)",
    "procesos": "Procesos de servicio (echo)",
}

GROUPS = [
    ("1. Elevación, MDT, MDS y LiDAR", ["elevacion", "mdt", "mds", "lidar"]),
    ("2. Ortofotos, cartografía topográfica y teselas", ["ortofotos", "cartografia"]),
    ("3. Vectorial: límites, nomenclátor, hidrografía, transporte, usos del suelo", ["vectorial", "hidrografia", "transporte", "usos_suelo", "direcciones", "poblaciones"]),
    ("4. Coordenadas y geodesia", ["coordenadas", "geodesia"]),
    ("5. Terremotos y volcanes", ["terremotos", "volcanes"]),
    ("6. Catálogos de metadatos y descargas", ["metadatos", "descarga"]),
    ("7. Otros servicios", ["geocodificacion", "energia", "fotogrametria", "rutas", "viz", "procesos"]),
]

# complejidad de integración y utilidad para agentes (criterio experto sobre evidencia de las sondas)
RATING = {
    "ogcproc-getelevation": ("Baja", "Muy alta"),
    "ogcproc-elevationprofile": ("Baja", "Alta"),
    "ogcproc-bufferelevation": ("Baja", "Alta"),
    "ogcproc-simplifiedstatistics": ("Baja", "Alta"),
    "ogcproc-coordinatestransform": ("Baja", "Muy alta"),
    "ogcproc-unitconversion": ("Baja", "Media"),
    "wcs-mdt": ("Media", "Alta (raster)"),
    "wcs-mds": ("Media", "Alta (raster)"),
    "apicov-mdt": ("Alta", "Baja mientras la descarga falle"),
    "wmts-pnoa-ma": ("Baja", "Alta (mapas)"),
    "wms-pnoa-ma": ("Baja", "Alta (mapas)"),
    "wfs-admin": ("Media", "Alta"),
    "apifeat-ign": ("Baja", "Muy alta"),
    "apifeat-idee": ("Baja", "Muy alta"),
    "cartociudad-geocoder": ("Baja", "Muy alta"),
    "arcgis-terremotos": ("Media", "Alta"),
    "csw-idee": ("Media", "Alta"),
    "cnig-descarga-directa": ("Bloqueada", "Nula vía API"),
    "cnig-descargas-web": ("Media", "Media (listados) y nula (ficheros)"),
}

def rating(x):
    if x["id"] in RATING:
        return RATING[x["id"]]
    fam = x["familia"]
    comp = {"elevacion": "Baja", "coordenadas": "Baja", "ortofotos": "Baja", "cartografia": "Baja",
            "vectorial": "Baja", "hidrografia": "Media", "transporte": "Media", "usos_suelo": "Media",
            "lidar": "Alta", "mdt": "Media", "mds": "Media", "geodesia": "Media", "terremotos": "Media",
            "metadatos": "Media", "descarga": "Alta", "direcciones": "Baja", "poblaciones": "Media",
            "geocodificacion": "Baja", "volcanes": "Baja", "energia": "Media", "fotogrametria": "Media",
            "rutas": "Baja", "viz": "Media", "procesos": "Baja"}.get(fam, "Media")
    util = {"elevacion": "Alta", "coordenadas": "Muy alta", "ortofotos": "Alta", "cartografia": "Alta",
            "vectorial": "Alta", "hidrografia": "Alta", "transporte": "Alta", "usos_suelo": "Alta",
            "lidar": "Alta", "mdt": "Alta", "mds": "Alta", "geodesia": "Alta", "terremotos": "Alta",
            "metadatos": "Media", "descarga": "Alta", "direcciones": "Alta", "poblaciones": "Media",
            "geocodificacion": "Muy alta", "volcanes": "Baja", "energia": "Media", "fotogrametria": "Baja",
            "rutas": "Baja", "viz": "Baja", "procesos": "Baja"}.get(fam, "Media")
    return comp, util

def esc(s):
    return str(s).replace("|", "\\|").replace("\n", " ")

def short_ep(ep):
    ep = ep.replace("https://", "").replace("http://", "")
    return ep if len(ep) <= 90 else ep[:88] + "…"

lines = []
w = lines.append

w("# Inventario de APIs y servicios de IGN, CNIG e IDEE")
w("")
w(f"Investigación empírica para `ign-cli`. **Fecha de trabajo: 2026-12-15** (ejecución 2026-12-17 UTC), "
  "directorio `/home/ubuntu/workspace/proyectos/ign-cli-research/`. Todas las cifras de HTTP, bytes y tiempos "
  "salen de `probes/api_*.py` y están volcadas en `samples/api_*.json`.")
w("")
w("## Metodología")
w("")
w("- Puntos de entrada probados: `https://api-processes.idee.es`, `https://api-features.ign.es`, "
  "`https://api-maps.ign.es`, `https://centrodedescargas.cnig.es`, `https://www.idee.es`, `https://datos.gob.es`.")
w("- Además se descubrieron por la página oficial de servicios IDE del IGN (`https://www.ign.es/web/ide-area-nodo-ide-ign`) "
  "y del CNIG (`servicios-web`): `api-features.idee.es`, `api-maps.idee.es`, `api-coverages.idee.es`, WMS/WFS/WCS/WMTS, "
  "ATOM, CSW, teselas TMS/XYZ/MVT y ArcGIS REST (`serviciosgis2.ign.es`, `certiserviciosgis.ign.es`).")
w("- Cada prueba: GET (o POST para procesos) con `User-Agent: ign-cli-research/0.1 (probe)`, timeout 30-90 s, "
  "pausas de 0,6-1 s entre peticiones, sin descargas masivas. Las respuestas grandes se leen con tope y se indica.")
w("- Estados: **VERIFIED** = petición real con datos válidos; **PARTIAL** = metadatos/parte del flujo funciona y "
  "otra parte falla (se detalla); **DOCUMENTED** = solo atributos leídos de documentación/capabilities, sin ejecución; "
  "**BLOCKED** = existe pero no se pudo usar (403/520/CAPTCHA); **UNAVAILABLE** = no existe.")
w("")

n = len(S)
cnt = {k: sum(1 for x in S if x["estado"] == k) for k in ["VERIFIED", "PARTIAL", "DOCUMENTED", "BLOCKED", "UNAVAILABLE"]}
w(f"**{n} servicios inventariados**: {cnt['VERIFIED']} VERIFIED, {cnt['PARTIAL']} PARTIAL, "
  f"{cnt['DOCUMENTED']} DOCUMENTED, {cnt['BLOCKED']} BLOCKED, {cnt['UNAVAILABLE']} UNAVAILABLE.")
w("")

w("## Hallazgos clave")
w("")
w("1. **Las tres APIs OGC son anónimas, rápidas y sin cuota visible.** No hay `Retry-After`, `X-RateLimit` ni claves en ninguna respuesta. "
  "`api-features.ign.es` (11 colecciones), `api-features.idee.es` (38), `api-maps.ign.es` (2), "
  "`api-maps.idee.es` (10), `api-coverages.idee.es` (26), `api-processes.idee.es` (11 procesos).")
w("2. **Elevación por coordenada y perfiles funcionan de verdad vía OGC API - Processes** (`getElevation`, "
  "`elevationProfile`, `bufferElevation`, `simplifiedStatistics`), con respuesta JSON síncrona en ~1 s. "
  "`elevationProfile` exige `GEOMETRYCOLLECTION`/`MULTIPOINT` (un `LINESTRING` devuelve el error lógico dentro de un HTTP 200).")
w("3. **`coordinatesTransform` funciona pero solo con `points` como array JSON `[x, y]`** (un punto por petición). "
  "El ejemplo del `openapi` es la referencia; con string devuelve HTTP 200 y cuerpo de error `InvalidParameterValue`.")
w("4. **El Centro de Descargas está parcialmente abierto**: catálogo, detalle y listado paginado (`archivosSerie`) "
  "responden sin autenticación, pero la descarga del fichero exige reCAPTCHA v3 (`preAutorizarDescarga`/`initDescargaDir` "
  "sin token → 403). No hay endpoint de descarga directa para agentes. En esta máquina **no** hubo bloqueo de IP.")
w("5. **Los WFS del IGN solo sirven GML** (`outputFormat=application/json` → 400 *not configured to handle...*). "
  "Para JSON/GeoJSON de hidrografía, transporte, direcciones o SIOSE usar `api-features.idee.es`.")
w("6. **Los WMS de GeoServer pueden exigir prefijo de namespace** (`geofisica:Ultimos10dias` funciona, `Ultimos10dias` no).")
w("7. **Descubrimiento inesperado de valor**: ArcGIS REST en `serviciosgis2.ign.es` (terremotos históricos, SIOSE, CORINE, "
  "poblaciones, teselas vectoriales) y `certiserviciosgis.ign.es` (SignA, redes geodésicas, RT viario, parques nacionales), "
  "con `query` JSON directo; y teselas XYZ (terrain-RGB), TMS, MVT y WMTS de LiDAR.")
w("8. **`api-coverages.idee.es` no permite descargar coberturas** en las pruebas (bbox → 500; sin subset → 500 'too large'; "
  "subset → cierre de conexión), aunque sí publica colecciones, extent y schema.")
w("9. **El CSW del IGN (`www.ign.es/csw-inspire/...`) devuelve 520**; el CSW de IDEE funciona y sirve ISO 19139 y los "
  "metadatos de los propios conjuntos (p. ej. `spaignMDT05`).")
w("10. **`www.ign.es/atom/ds.es.xml` es la vía de descarga directa sin CAPTCHA** para NGBE, hidrografía y unidades administrativas; "
  "los LiDAR/MTN/ortofotos no están ahí.")
w("")

w("## Tablas por familia")
w("")
w("Cada fila remite a la ficha completa (incluida la prueba concreta con fecha, HTTP y bytes) en "
  "`samples/api_inventory_servicios.json`. En la columna *Endpoint* se omite el esquema y el host para no partir la tabla; el host completo está en el JSON.")
w("")

src = {"VERIFIED": "sonda propia", "PARTIAL": "sonda propia", "DOCUMENTED": "docs/capabilities", "BLOCKED": "sonda propia"}
for title, fams in GROUPS:
    w(f"### {title}")
    w("")
    w("| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for fam in fams:
        for x in [y for y in S if y["familia"] == fam]:
            c, u = rating(x)
            w(f"| `{x['id']}` | {esc(x['nombre'])} | {esc(x['organismo'])} | {esc(x['protocolo'])} | "
              f"`{esc(short_ep(x['endpoint']))}` | {esc(x['parametros'])[:400]} | {esc(x['formato'])[:160]} | "
              f"{esc(x['auth'])} | {c} | {u} | **{x['estado']}** |")
    w("")

w("## Notas de prueba por servicio")
w("")
w("Formato: `id` — evidencia (fecha, HTTP, bytes, tiempos y rarezas).")
w("")
for fam in ["elevacion", "mdt", "mds", "lidar", "ortofotos", "cartografia", "vectorial", "hidrografia", "transporte",
            "usos_suelo", "direcciones", "poblaciones", "geodesia", "coordenadas", "terremotos", "volcanes",
            "metadatos", "descarga", "geocodificacion", "energia", "fotogrametria", "rutas", "viz", "procesos"]:
    sub = [y for y in S if y["familia"] == fam]
    if not sub:
        continue
    w(f"### {FAM_LABEL[fam]}")
    w("")
    for x in sub:
        w(f"- **`{x['id']}`** ({x['estado']}): {x['notas']}")
    w("")

w("## Resumen de pruebas HTTP (evidencia cruda)")
w("")
w("### Puntos de entrada (2026-12-15)")
w("")
w("| URL | HTTP | Bytes | Content-Type |")
w("|---|---|---|---|")
for u, st, b, ct in [
    ("https://api-processes.idee.es", 200, 2274, "application/json"),
    ("https://api-processes.idee.es/conformance", 200, 769, "application/json"),
    ("https://api-processes.idee.es/collections", 200, 5197, "application/json"),
    ("https://api-processes.idee.es/processes", 200, 29745, "application/json"),
    ("https://api-processes.idee.es/openapi", 200, 20001, "application/vnd.oai.openapi+json (lectura truncada)"),
    ("https://api-features.ign.es", 200, 3140, "application/json"),
    ("https://api-features.ign.es/conformance", 200, 1234, "application/json"),
    ("https://api-features.ign.es/collections", 200, 75871, "application/json"),
    ("https://api-features.ign.es/openapi", 200, 203012, "openapi+json"),
    ("https://api-maps.ign.es", 200, 3034, "application/json"),
    ("https://api-maps.ign.es/conformance", 200, 524, "application/json"),
    ("https://api-maps.ign.es/collections", 200, 13430, "application/json"),
    ("https://api-maps.ign.es/openapi", 200, 36445, "openapi+json"),
    ("https://api-features.idee.es/collections", 200, 271094, "application/json"),
    ("https://api-maps.idee.es/collections", 200, 45487, "application/json"),
    ("https://api-coverages.idee.es", 200, 2801, "application/json"),
    ("https://api-coverages.idee.es/collections", 200, 138705, "application/json"),
    ("https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?bbox=...&f=COG", 500, 265, "text/html"),
    ("https://centrodedescargas.cnig.es", 200, 39380, "text/html"),
    ("https://centrodedescargas.cnig.es/CentroDescargas/servicios-web", 200, 52535, "text/html"),
    ("https://centrodedescargas.cnig.es/CentroDescargas/preAutorizarDescarga (POST sin token)", 403, 154, "text/html"),
    ("https://www.idee.es", 200, 20001, "text/html (lectura truncada)"),
    ("https://www.idee.es/csw-inspire-idee/srv/spa/csw?REQUEST=GetCapabilities", 200, 18897, "application/xml"),
    ("https://www.ign.es/atom/ds.es.xml", 200, 19662, "application/xml"),
    ("https://www.ign.es/csw-inspire/srv/spa/csw?REQUEST=GetCapabilities", 520, 0, "-"),
    ("https://datos.gob.es/api", 200, 14, "application/json"),
    ("https://datos.gob.es/apidata/catalog/dataset?_pageSize=2&_sort=title", 200, 800, "application/json"),
]:
    w(f"| {u} | {st} | {b} | {ct} |")
w("")
w("### GetCapabilities (todos HTTP 200, 2026-12-15)")
w("")
w("| Familia | Servicio | HTTP | Bytes | Título |")
w("|---|---|---|---|---|")
cap = json.load(open(os.path.join(ROOT, "samples", "api_11_capabilities_summary.json"), encoding="utf-8"))
for c in cap:
    w(f"| {c['familia']} | {c['base']} | {c['status']} | {c['bytes']} | {esc(c['title'] or '')[:120]} |")
w("")
w("### Peticiones de datos")
w("")
w("| Prueba | HTTP | Bytes | Tiempo | Content-Type |")
w("|---|---|---|---|---|")
for r in json.load(open(os.path.join(ROOT, "samples", "api_13_data_requests.json"), encoding="utf-8")):
    w(f"| {r['name']} | {r['status']} | {r['bytes']} | {r['ms']} ms | {r['ct']} |")
for r in json.load(open(os.path.join(ROOT, "samples", "api_15_varios.json"), encoding="utf-8")):
    w(f"| {r['name']} | {r['status']} | {r['bytes']} | {r['ms']} ms | {r['ct']} |")
w("")

w("## Límites, cuotas y autenticación (lo observado)")
w("")
w("- **Autenticación**: ninguna de las APIs OGC, WMS/WFS/WCS/WMTS, CSW, ATOM, ArcGIS REST ni CartoCiudad pidió clave. "
  "Solo el Centro de Descargas exige interacción humana (reCAPTCHA v3) para bajar ficheros.")
w("- **Cuotas/cabeceras**: no se observaron `X-RateLimit-*` ni `Retry-After`. Sí `cf-cache-status: HIT` en `www.ign.es` (Cloudflare) "
  "y `Cache-Control: public, max-age=14400` en WFS.")
w("- **Paginación**: en API-Features siempre `numberMatched`, `numberReturned` y `links` con `rel=next/prev`; `limit` alto "
  "(100.000) se acepta sin error pero tarda 53 s y devuelve >3 MB: usar `limit<=100` y paginar. "
  "En ArcGIS REST: `resultRecordCount`, `resultOffset`, `where`, `geometry`, `outFields`, `f=json|geojson`.")
w("- **Tamaños de respuesta**: `administrativeunit` con polígonos municipales devuelve decenas de KB por feature (Madrid 71 KB); "
  "`nuc?limit=1` 102 KB; `address` de Madrid 13 s (3413 B, 2 registros). Conviene `propertyname`/`outFields`.")
w("- **Errores lógicos con HTTP 200** en `api-processes` (`InvalidParameterValue` en el cuerpo) — la CLI debe inspeccionar el cuerpo.")
w("")

w("## Recomendación de implementación para `ign-cli` (ordenado por valor/coste)")
w("")
w("1. `elevation` / `profile` / `stats` / `transform` sobre `api-processes.idee.es` (JSON, síncrono, sin auth). Incluir "
  "unidad de pruebas para `points` array y `GEOMETRYCOLLECTION`.")
w("2. `search`/`get` vectorial sobre `api-features.ign.es` y `api-features.idee.es` (`bbox`, `limit`, `crs`, paginación).")
w("3. `tile` sobre WMTS/TMS/XYZ y `map` sobre API-Maps (`f=png` obligatorio).")
w("4. `geocode` sobre CartoCiudad (`candidates`/`find`/`reverseGeocode`).")
w("5. `raster`/`mod` sobre WCS MDT/MDS (GeoTIFF con `SUBSET`).")
w("6. `catalog` sobre CSW IDEE y ATOM; `earthquakes` sobre ArcGIS FeatureServer; `download` solo ATOM (avisar que CNIG exige CAPTCHA).")
w("7. `layers`/`describe` con nombre de capa correcto (WMS pueden necesitar prefijo de namespace).")
w("")

w("## Limitaciones del entorno")
w("")
w("- `centrodedescargas.cnig.es` respondió con normalidad en esta máquina; no se reprodujo el bloqueo por IP de trabajos previos.")
w("- `www.ign.es/csw-inspire/...` devuelve 520 (CDN), no 403.")
w("- Las pruebas de `elevationProfile` y GeoServer se hicieron con el bbox de Madrid (huso 30) para que los resultados sean comparables.")
w("- No se han hecho descargas masivas, ni se ha intentado resolver ni eludir reCAPTCHA, ni se han usado credenciales.")
w("")

w("## Reproducción")
w("")
w("```")
w("cd /home/ubuntu/workspace/proyectos/ign-cli-research")
w("python3 probes/api_01_entrypoints.py")
w("python3 probes/api_02_collections.py")
w("python3 probes/api_03_landing_openapi.py")
w("python3 probes/api_04_processes.py")
w("python3 probes/api_05_execute_processes.py")
w("python3 probes/api_06_variants.py")
w("python3 probes/api_07_coordtransform_array.py")
w("python3 probes/api_08_scne_apis.py")
w("python3 probes/api_09_ogcapi_queries.py")
w("python3 probes/api_10_coverages.py")
w("python3 probes/api_11_getcapabilities.py")
w("python3 probes/api_13_data_requests.py")
w("python3 probes/api_14_arcgis_cnig.py")
w("python3 probes/api_15_varios.py")
w("python3 probes/api_16_series_limit.py")
w("python3 probes/api_17_build_inventory.py")
w("python3 probes/api_18_build_md.py")
w("```")
w("")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
print("escrito", OUT, len(lines), "líneas")
