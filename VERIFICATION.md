# Verificación empírica de servicios IGN / CNIG / IDEE (ign-cli)

**Fecha de ejecución:** 2026-12-17 (UTC; el contexto de trabajo está fechado 2026-12-15).
**Entorno:** servidor Oracle Cloud (IP de datacenter), Linux, Python 3.14 + `requests` 2.33.
**Método:** peticiones reales con `User-Agent: ign-cli-research/0.1 (probe)`, timeout 30-60 s, pausa de cortesía de 0,4-1 s entre peticiones, respuestas pequeñas. No se ha hecho login, ni se ha eludido CAPTCHA/reCAPTCHA/bloqueos. Las respuestas binarias no se guardan: solo cabecera HTTP, tamaño, tipo MIME, dimensiones y bytes mágicos en `samples/*.meta.json`.
**Scripts:** `probes/`. **Muestras:** `samples/` (todas las generadas por esta verificación son < 50 KB).

---

## 1. Resumen de resultados

| # | Caso | Clasificación | Servicio / endpoint principal | Evidencia (HTTP, tiempo, tamaño) | ¿CLI en 1 petición? |
|---|------|---------------|------------------------------|-----------------------------------|---------------------|
| 1 | Elevación de coordenada (Almería) | **VERIFIED** | POST `api-processes.idee.es/processes/getElevation/execution` (WKT) | 200, ~1,6 s, 77 B JSON → 17,261 m | Sí (POST JSON, WKT obligatorio) |
| 2 | Perfil de elevación Sierra Nevada | **VERIFIED** | POST `api-processes.idee.es/processes/elevationProfile/execution` | 200, ~1,5 s, 6.684 B JSON (52 puntos) | Sí (MULTIPOINT WKT) |
| 3 | Límites administrativos de Almería | **VERIFIED** | `api-features.ign.es` `administrativeunit` + WFS `unidades-administrativas` | 200, 0,3-0,5 s; 3,76 MB (2 features) / WFS 6.789 B | Sí, pero paginar y evitar geometrías pesadas |
| 4 | Buscar entidad por nombre | **VERIFIED** | CartoCiudad geocoder + `api-features.ign.es` `namedplace` (`etiqueta`) + WFS `ngbe` | 200, 54-380 ms, 1,3-4,3 KB JSON/XML | Sí (una llamada; CartoCiudad `find` da coords) |
| 5 | Transformar EPSG:4326 → EPSG:25830 | **VERIFIED** | POST `api-processes.idee.es/processes/coordinatesTransform/execution` | 200, ~55 ms, 58 B JSON | Sí (un punto por petición) |
| 6 | Ortofoto de Madrid | **VERIFIED** | WMS `ign.es/wms-inspire/pnoa-ma`, WMTS `ign.es/wmts/pnoa-ma`, XYZ `tms-pnoa-ma.idee.es`, OGC API-Maps | 200, 27-984 ms, JPEG 83.850 B / PNG 796.722 B | Sí |
| 7 | Ortofotos históricas de Madrid | **VERIFIED** | WMS `ign.es/wms/pnoa-historico` (+ Fototeca `wms-fototeca.idee.es/fototeca`) | 200, 26-368 ms, 42 capas PNOA/históricas | Sí (una capa/año por petición) |
| 8 | Muestra pequeña de MDT | **VERIFIED** (WCS) / API-Coverages con error | WCS `servicios.idee.es/wcs-inspire/mdt` | 200, ~62 ms, TIFF 584 B (8×8 px) / PNG 153 B | Sí (WCS GetCoverage por subset) |
| 9 | Localizar archivos LiDAR PNOA | **PARTIAL** (listado VERIFIED, descarga bloqueada) | POST `centrodedescargas.cnig.es/CentroDescargas/archivosSerie` | 200, ~2,4 s, 74.903 B HTML → 1 LAZ de 69,39 MB | Listar sí; descargar exige reCAPTCHA/firma humana |
| 10 | LiDAR recortado por bbox | **UNAVAILABLE** (nube de puntos); alternativa ráster VERIFIED | Sin servicio de recorte LiDAR; WCS MDS `wcs-mds.idee.es/mds` | WCS MDS 200, ~102 ms, TIFF 3.656 B | No para nube de puntos; sí ráster derivado |
| 11 | Terremotos recientes en España | **VERIFIED** | GeoRSS `ign.es/ign/RssTools/sismologia.xml` | 200, ~30 ms, 9.174 B XML (14 eventos) | Sí (feed XML) |
| 12 | Usos del suelo (SIOSE / CORINE) | **VERIFIED** | WFS/WMS/API-Features ocupación suelo (CORINE) + catálogo Centro de Descargas (SIOSE/CORINE) | 200, 42-996 ms, 2,8-35 KB; imágenes 20.235 B | Sí para CORINE; SIOSE es descarga empaquetada |
| 13 | Generar mapa de una zona por bbox | **VERIFIED** | WMS `ign.es/wms-inspire/ign-base` y `pnoa-ma`; OGC API-Maps `api-maps.idee.es` | 200, 30 ms-3,4 s, PNG 622.855 B / 663.045 B (1024×768) | Sí |

**Recuento:** 11 VERIFIED, 1 PARTIAL (caso 9), 1 UNAVAILABLE (caso 10; el ráster alternativo sí está verificado).
Todos los servicios principales de IGN/IDEE respondieron 200 desde este servidor el 2026-12-17. El Centro de Descargas respondió 200 en páginas y listados (no hubo 403/429 de IP en esta ejecución); la única respuesta 403 fue al intentar iniciar una descarga sin el formulario humano (`initDescargaDir`, caso 9).

---

## 2. Hallazgos transversales, límites y bloqueos

### 2.1. `api-processes.idee.es` (procesos OGC API Processes)
- Ejecución **síncrona**: `POST /processes/{id}/execution` devuelve HTTP 200 con el resultado en el cuerpo (no hay polling de job).
- 11 procesos: `simplifiedStatistics`, `getElevation`, `bufferElevation`, `elevationProfile`, `coordinatesTransform`, `unitConversion`, `coordinatesTransformGML`, `bsq-fotogramas`, `radiacion_solar`, `entidad_cercana`, `echo`.
- **WKT obligatorio** en `getElevation`/`elevationProfile`: `formato: "wkt"`. Con GeoJSON el servicio devuelve HTTP 200 pero cuerpo `{"code":"InvalidParameterValue","description":"Error updating job"}`. `LINESTRING` también es rechazado en `elevationProfile`; hay que usar `MULTIPOINT` (con coma **y espacio** entre puntos) o `GEOMETRYCOLLECTION`.
- `getElevation`: 1 punto ~1,6 s; 50 puntos ~1,7 s y 1.428 B. Fuera de cobertura devuelve el centinela `-9999`. Polígono/multigeometría no soportado según la descripción; `MULTIPOINT` sí funciona.
- `coordinatesTransform`: `points` debe ser un array plano `[x, y]` (ejemplo oficial: `[239137.87, 4142432.54]`), `source` y `target` numéricos (ej. 4326/25830). Un array de pares o un string devuelven HTTP 200 con `InvalidParameterValue`. **Un solo punto por petición**; para lotes hay que iterar.
- `elevationProfile`: `distance` en metros (por defecto 20; mínimo anunciado 5). En un tramo de ~5 km con `distance=100` devolvió 52 puntos (incluye extremos) y claves `crs`, `values`, `distancias_sub`. En un tramo corto (~354 m) con `distance` por defecto o 5 devolvió solo 2 puntos (empírico: el comportamiento en tramos cortos no coincide con lo que sugiere la documentación; probar y validar).
- `simplifiedStatistics` acepta `bbox` en EPSG:4326 y devuelve `min/max/avg/std`.

### 2.2. `api-features.ign.es` / `api-features.idee.es`
- Colecciones IGN (11): `administrativeboundary`, `administrativeunit`, `namedplace`, `nuc`, `opob`, `sin_toponimo`, `red_ergnss`, `red_nap`, `red_regente`, `red_roi`, `red_mareografos`.
- Colecciones IDEE (38): direcciones, ocupación del suelo (`landcoverunit`), hidrografía, transporte, etc. (catálogo completo en `samples/00_catalog.json`).
- **Filtros por propiedad funcionan**: `nameunit=Almería` en `administrativeunit`, `etiqueta=Sierra Nevada` en `namedplace`. El parámetro `q` **se ignora** en `namedplace` (devolvía resultados por defecto, p. ej. Cabo Ortegal) y `nombre` provoca HTTP 500. `bbox` funciona en ambas colecciones.
- **Límite de `limit`:** se probó `limit=10000` en `administrativeunit` y devolvió **los 8.294 municipios en una sola respuesta de 1.187.173.662 bytes** (HTTP 200). No hay un corte útil de servidor; el cliente debe paginar con `limit` moderado (~100-500) y seguir el enlace `rel=next` (`offset=`).
- Las respuestas incluyen la geometría completa aunque solo se busquen atributos: `nameunit=Almería&limit=5` → 3.761.300 B (2 unidades: provincia y municipio; municipio con 4.352 vértices); `bbox` de Almería con 5 por página → 3.852.431 B. No se encontró un parámetro documentado tipo `skipGeometry` en la API de features de IGN; para un CLI conviene ofrecer `--no-geometry` recortando en cliente o usar WFS con `PROPERTYNAME`.
- Paginación verificada: `limit=1&bbox=...` devuelve `next` con `offset=1&...`; página 2 devuelve el siguiente municipio (Gádor).

### 2.3. WMS / WMTS / WCS / API-Maps
- **WMS** (`www.ign.es/wms-inspire/pnoa-ma`, `ign-base`, `pnoa-historico`, `servicios.idee.es/wms-inspire/mdt`, `ocupacion-suelo`):
  - Límite de tamaño: `WIDTH`/`HEIGHT` deben estar entre **1 y 4096 px**. Pedir 5000×5000 devuelve **HTTP 200** pero con `ServiceExceptionReport` XML de 477 B (`WIDTH and HEIGHT must be between 1 and 4096 pixels`). Un CLI debe inspeccionar el `Content-Type`/cuerpo, no solo el código HTTP.
  - WMS 1.3 con `CRS=EPSG:4326` usa **BBOX lat,lon,lat,lon**; API-Maps con CRS84 usa **lon,lat,lon,lat**. WCS en EPSG:25830 usa ejes **`x`/`y`** en metros (no `E`/`N`).
  - Teselas históricas sin datos pueden devolver **HTTP 200 y un JPEG de ~379 B** (probable tesela vacía). No fiarse solo del código HTTP; comprobar tamaño/imagen.
- **WMTS** (`www.ign.es/wmts/pnoa-ma`): capa `OI.OrthoimageCoverage`, TileMatrixSets `GoogleMapsCompatible`, `EPSG:4326`, `EPSG:4258`, `EPSG:25830`, `EPSG:3857`, etc.; formatos `image/jpeg`, `image/png`. Con `GoogleMapsCompatible`, `TILEROW` crece hacia el sur (`row = y` de XYZ); el `TILEROW` invertido devuelve otra tesela. La tesela XYZ equivalente (`tms-pnoa-ma.idee.es/1.0.0/pnoa-ma/{z}/{x}/{-y}.jpeg`) devolvió exactamente el mismo tamaño (21.776 B) para Madrid z14.
- **WCS 2.0.1** (`servicios.idee.es/wcs-inspire/mdt`): 17 coberturas (`Elevacion25830_{5,25,200,500,1000}`, `Elevacion4258_*`, `Elevacion4326_1000`, `Elevacion4083_*`). `DescribeCoverage` confirma rejilla y `nativeFormat=COG`. `GetCoverage` con `subset=x(min,max)&subset=y(min,max)` devuelve TIFF/PNG directamente. Límite de salida: **máx. 4096 px** por lado (error HTTP 400 `ExceptionReport`: `width and height ... must be no more than MAXSIZE=4096`).
- **OGC API-Coverages** (`api-coverages.idee.es`): el catálogo responde (26 coberturas), pero `GET /collections/{id}/coverage?f=json&bbox=...` devuelve **HTTP 500** (265 B HTML "Internal Server Error"); una prueba exploratoria con `subset` provocó incluso cierre de conexión. No es una vía fiable a fecha de hoy; usar WCS.
- **OGC API-Maps** (`api-maps.idee.es`, `api-maps.ign.es`): `/collections/{id}/map?f=png&bbox=...&width=...&height=...&crs=...` funciona. Con `width=5000&height=5000` devuelve **HTTP 500** con cuerpo JSON `{"code":"NoApplicableCode","description":"query error (check logs)"}` (110 B; curiosamente con `Content-Type: image/png`). No se ha determinado el máximo exacto de API-Maps; 1024×768 y 512×512 funcionan.
- **Centro de Descargas** (`centrodedescargas.cnig.es`): las páginas de serie, el listado AJAX `archivosSerie` y `detalleArchivo` responden 200 desde esta IP el 2026-12-17 (la página de LiDAR 3ª cobertura tarda ~8,8 s y pesa 229 KB). La **descarga** usa un formulario `formDescargaDir` protegido con reCAPTCHA y una firma `navSignature` generada en cliente (`validarFormularioHumano`); el intento directo `GET initDescargaDir?secuencial=...` devolvió **HTTP 403** (154 B, nginx). No se intentó simular la firma ni el CAPTCHA. Conclusión: listar/localizar es automatizable; descargar el binario requiere navegador/humano.

### 2.4. Otros
- `cartociudad.es/geocoder/api/geocoder/candidates` devuelve `lat=0.0`, `lng=0.0`, `geom=null` para resultados de tipo `poblacion`; `find` sí devuelve lat/lng y geometría. Para coordenadas de una dirección usar `find`.
- `epsg.io/trans?...` (servicio no oficial) redirige a `https://epsg.io/docs` (HTTP 200, HTML 33.901 B): **no es una API utilizable** tal como se llamó. No hay `pyproj` instalado en este entorno.
- USGS EPQS (`epqs.nationalmap.gov/v1/json`) no cubre España: llamada con lon -2.46, lat 36.84 devolvió HTTP 200, 18 s, 36 B `"Invalid or missing input parameters."` (en una prueba previa devolvió 504 timeout). No sirve como alternativa.
- `api-maps` y `api-features` sirven JSON/XML; `api-processes` JSON. No se observaron rate-limits explícitos (cabeceras `X-RateLimit-*` ausentes en las respuestas comprobadas).

---

## 3. Detalle por caso

Las consultas exactas, parámetros y tiempos están también en `samples/caseNN_results.json` y los scripts en `probes/`.

### Caso 1 — Elevación de una coordenada de Almería (`probes/elev_01_almeria.py`)
**Clasificación: VERIFIED.**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `POST https://api-processes.idee.es/processes/getElevation/execution` body `{"inputs":{"geom":"POINT(-2.46 36.84)","formato":"wkt"}}` | 200 | 1.614,8 ms | 77 B | JSON | `{"id":"GetElevacion","values":[17.26099967956543]}` → **17,261 m** |
| Igual + `"withCoord":true` | 200 | 1.566,9 ms | 139 B | JSON | `values:[[-2.46,36.84,17.26099967956543]]` |
| Igual pero `geom` GeoJSON (`{"type":"Point","coordinates":[-2.46,36.84]}`), `formato:"geojson"` | 200 | 64,6 ms | 80 B | JSON | `{"code":"InvalidParameterValue","description":"Error updating job"}` |
| `MULTIPOINT` de 50 puntos + `formato:"wkt"` | 200 | 1.692,1 ms | 1.428 B | JSON | 50 valores (primeros: 167,541; 196,305; 204,983) |
| `simplifiedStatistics` body `{"inputs":{"bbox":[-2.47,36.83,-2.45,36.85]}}` | 200 | 2.510,6 ms | 198 B | JSON | min -0,267; max 95,532; avg 22,966; std 18,929 |
| `POINT(0 0)` | 200 | 73,7 ms | 65 B | JSON | `values:[-9999]` (fuera de cobertura) |
| Contraste USGS EPQS `GET https://epqs.nationalmap.gov/v1/json?x=-2.46&y=36.84&wkid=4326&units=Meters&includeDate=false` | 200 | 18.068,4 ms | 36 B | JSON/texto | `Invalid or missing input parameters.` |

**Límites:** WKT solamente; un `POINT` o `MULTIPOINT` con coma+espacio; GeoJSON no funciona; fuera de España/cobertura `-9999`. No hay máximo probado de puntos; 50 puntos funciona.
**Veredicto CLI:** **viable en una sola petición POST** (~1,6 s). Comando tipo `ign elevation --lat 36.84 --lon -2.46` debe construir WKT y mapear `-9999` a "sin datos". Para lotes, un único `MULTIPOINT` es más eficiente que N peticiones.

### Caso 2 — Perfil de elevación Sierra Nevada (`probes/elev_02_perfil_sierra_nevada.py`)
Tramo Pradollano (`-3.3960 37.0945`) → Veleta (`-3.3661 37.0558`), ~5 km.

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `POST .../elevationProfile/execution` body `{"inputs":{"geom":"MULTIPOINT(-3.3960 37.0945, -3.3661 37.0558)","formato":"wkt","distance":100,"withCoord":true,"withDistances":true}}` | 200 | 1.542,7 ms | 6.684 B | JSON | 52 puntos; 2.215,4 m → 3.381,35 m; último `[-3.3661,37.0558,3381.35]`; claves `id,crs,values,distancias_sub` |
| Mismo tramo, `distance:500` sin coordenadas | 200 | 1.214,1 ms | 351 B | JSON | `values` solo altitudes |
| Tramo corto `MULTIPOINT(-3.3960 37.0945, -3.3920 37.0945)` (sin `distance`) | 200 | 765,4 ms | 124 B | JSON | solo 2 valores (extremos) |
| Mismo tramo corto con `distance:5` | 200 | 973,5 ms | 124 B | JSON | solo 2 valores |
| `LINESTRING(...)` | 200 | 1.171,4 ms | 80 B | JSON | `InvalidParameterValue` |

**Límites:** `MULTIPOINT` WKT con formato `"x y, x y"`; `LINESTRING` no; `distance` en metros (500 → ~9 puntos en 5 km; 100 → 52). En tramo corto (~354 m) el servidor devolvió solo extremos con `distance` 5 y por defecto (revisar en implementación; quizá redondeo de tramos o umbral interno).
**Veredicto CLI:** **viable en una petición POST** (~1,2-1,5 s). Definir `--distance` con valor por defecto razonable (p. ej. 50-100 m) y validar que el WKT use `MULTIPOINT` con espacio tras la coma. La salida con `withCoord`+`withDistances` permite dibujar el perfil directamente.

### Caso 3 — Límites administrativos de Almería (`probes/admin_03_almeria_limites.py`)
**Clasificación: VERIFIED.**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://api-features.ign.es/collections/administrativeunit/items?nameunit=Almería&limit=5` | 200 | 395,2 ms | 3.761.300 B | JSON (GeoJSON) | 2 features (provincia y municipio); municipio id 1174544, `nationalcode=34010404013`, MultiPolygon 4.352 vértices, bbox `[-3.037,35.938,-2.202,37.000]` |
| `GET .../administrativeunit/items?bbox=-2.50,36.80,-2.42,36.88&limit=5` | 200 | 530,4 ms | 3.852.431 B | JSON | `numberMatched=10`; nombres: Almería, Gádor, Huércal de Almería, Viator, Almería |
| `GET .../administrativeunit/items?bbox=-2.50,36.80,-2.42,36.88&limit=1` | 200 | 137,1 ms | 681.719 B | JSON | 1 feature + `rel=next` con `offset=1` |
| `GET` URL del `next` (página 2) | 200 | 104,2 ms | 68.245 B | JSON | Gádor |
| `GET https://www.ign.es/wfs-inspire/unidades-administrativas?SERVICE=WFS&REQUEST=GetCapabilities&VERSION=2.0.0` | 200 | 30,3 ms | 32.115 B | XML | tipos `au:AdministrativeBoundary`, `au:AdministrativeUnit` |
| `GET ...?SERVICE=WFS&REQUEST=GetFeature&VERSION=2.0.0&TYPENAMES=au:AdministrativeUnit&COUNT=1&BBOX=-2.50,36.80,-2.42,36.88,EPSG:4326&SRSNAME=EPSG:4326` | 200 | 24,1 ms | 6.789 B | GML 3.2.1 | 1 unidad administrativa |

**Límites:** `nameunit=Almería` devuelve **2** unidades (provincia y municipio); filtrar además por `nationallevel`/`nationallevelname` o revisar propiedades en cliente. `limit=10000` devolvió 8.294 municipios en **1.187.173.662 B** (HTTP 200) — evitar; paginar. Las geometrías son grandes (3,76 MB para 2 features).
**Veredicto CLI:** **viable en una petición**, pero con paginación e impresión de solo propiedades por defecto; ofrecer `--geometry`/`--full` explícito. Para Almería conviene aceptar `--name` + `--level municipio|provincia` si se quiere desambiguar.

### Caso 4 — Buscar entidad geográfica por nombre (`probes/geo_04_nomenclator_geocoder.py`)
**Clasificación: VERIFIED.**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://www.cartociudad.es/geocoder/api/geocoder/candidates?q=Almería&limit=3` | 200 | 106,3 ms | 1.275 B | JSON | 3 candidatos (poblacion, poblacion, Municipio); en `poblacion` `lat/lng=0` y `geom=null` |
| `GET .../find?q=Puerta del Sol, Madrid` | 200 | 265,7 ms | 1.938 B | JSON | 1 resultado, `lat=40.41688`, `lng=-3.70339`, `geom=MULTILINESTRING(...)` |
| `GET .../candidates?q=Sierra Nevada&limit=3` | 200 | 169,8 ms | 1.413 B | JSON | incluye "Sierra Nevada, Sierra Nevada (Monachil)" |
| `GET https://api-features.ign.es/collections/namedplace/items?etiqueta=Sierra Nevada&limit=5` | 200 | 53,9 ms | 4.276 B | JSON | 5 features con `etiqueta`, `tipo`, `codigo_ngbe`, `fuente` |
| `GET .../namedplace/items?q=Sierra Nevada&limit=3` | 200 | 3.713,2 ms | 3.103 B | JSON | **`q` ignorado**: devuelve Cabo Ortegal, Punta do Limo… |
| `GET .../namedplace/items?etiqueta=Sierra&limit=3` | 200 | 56,4 ms | 3.043 B | JSON | 3 features con etiqueta exacta "Sierra" |
| `GET .../namedplace/items?bbox=-3.45,37.00,-3.30,37.15&limit=3` | 200 | 379,4 ms | 3.224 B | JSON | mirador/paraje… |
| `GET https://www.ign.es/wfs-inspire/ngbe?SERVICE=WFS&REQUEST=GetFeature&VERSION=2.0.0&TYPENAMES=gn:NamedPlace&COUNT=1&SRSNAME=EPSG:4326` | 200 | 199,3 ms | 3.355 B | GML 3.2.1 | 1 NamedPlace |

**Límites:** en `namedplace` usar `etiqueta` (no `q`; `nombre` da 500). `etiqueta` parece búsqueda exacta ("Sierra" devuelve "Sierra", no "Sierra Nevada"). CartoCiudad `candidates` no da coordenadas para poblaciones; usar `find` o WFS/API Features para coords.
**Veredicto CLI:** **viable en una petición** (~50-270 ms). Comando tipo `ign geocode "Puerta del Sol, Madrid"` → CartoCiudad `find`; `ign toponym "Sierra Nevada"` → Nomenclátor con `etiqueta`. Documentar que son dos fuentes con propósitos distintos.

### Caso 5 — Transformar EPSG:4326 → EPSG:25830 (`probes/crs_05_transform.py`)
**Clasificación: VERIFIED.**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `POST .../coordinatesTransform/execution` body `{"inputs":{"points":[-2.46,36.84],"source":4326,"target":25830}}` | 200 | 55,0 ms | 58 B | JSON | `{"x":548147.7641124295,"y":4077259.332001252}` |
| Reversa `points:[548147.764,4077259.332]`, source 25830 → target 4326 | 200 | 50,8 ms | 59 B | JSON | `{"x":-2.46000000126,"y":36.83999999999}` |
| `points:[[-2.46,36.84],[-3.70,40.42]]` | 200 | 46,2 ms | 80 B | JSON | `InvalidParameterValue` |
| `points:"-2.46,36.84"` | 200 | 50,1 ms | 80 B | JSON | `InvalidParameterValue` |
| `GET https://epsg.io/trans?x=-2.46&y=36.84&s_srs=4326&t_srs=25830` | 200 | 93,0 ms | 33.901 B | HTML | redirige a `https://epsg.io/docs`; no es API |

**Límites:** un solo punto por petición (array plano `[x,y]`), `source`/`target` numéricos; no hay `pyproj` local en este entorno; EPSG.io no sirve como API tal como se probó.
**Veredicto CLI:** **viable en una petición** (~50 ms). Para transformar listas, iterar o transformar en bloque localmente (añadiendo pyproj como dependencia opcional) para no hacer N llamadas. `ign transform --from 4326 --to 25830 -2.46 36.84`.

### Caso 6 — Ortofoto de zona de Madrid (`probes/ortho_06_madrid.py`)
BBOX Madrid: `40.40,-3.72,40.43,-3.68` (EPSG:4326, lat/lon).

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://www.ign.es/wms-inspire/pnoa-ma?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0` | 200 | 31,4 ms | 27.902 B | XML | capa `OI.OrthoimageCoverage` |
| `GetMap` `LAYERS=OI.OrthoimageCoverage&CRS=EPSG:4326&BBOX=40.40,-3.72,40.43,-3.68&WIDTH=512&HEIGHT=512&FORMAT=image/jpeg` | 200 | 27,1 ms | 83.850 B | image/jpeg | 512×512 |
| Igual `WIDTH=5000&HEIGHT=5000` | 200 | 29,8 ms | 477 B | XML | `ServiceException`: WIDTH/HEIGHT entre 1 y 4096 |
| `GET https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetCapabilities&VERSION=1.0.0` | 200 | (no cronometrado en esta pasada; ~46 ms en exploración) | 116.001 B | XML | capa `OI.OrthoimageCoverage`; TMS `GoogleMapsCompatible`, `EPSG:4326/4258/25830/3857/…`; formatos JPEG/PNG |
| `GetTile` `LAYER=OI.OrthoimageCoverage&STYLE=default&FORMAT=image/jpeg&TILEMATRIXSET=GoogleMapsCompatible&TILEMATRIX=14&TILEROW=6177&TILECOL=8023` | 200 | 29,3 ms | 21.776 B | image/jpeg | tesela 256×256 de Madrid |
| `GET https://tms-pnoa-ma.idee.es/1.0.0/pnoa-ma/14/8023/10206.jpeg` | 200 | 56,1 ms | 21.776 B | image/jpeg | misma tesela (TMS con y invertida) |
| `GET https://api-maps.idee.es/collections/OI.OrthoimageCoverage/map?f=png&bbox=-3.72,40.40,-3.68,40.43&width=512&height=512&crs=http://www.opengis.net/def/crs/OGC/1.3/CRS84` | 200 | 984,4 ms | 796.722 B | image/png | 512×512 |
| Mismo API-Maps con `width=5000&height=5000` | 500 | 181,4 ms | 110 B | JSON (Content-Type image/png) | `NoApplicableCode: query error (check logs)` |

**Límites:** WMS 1-4096 px (error camuflado en HTTP 200); API-Maps 5000 falla; WMTS/XYZ tesela estándar. BBOX de WMS 1.3 EPSG:4326 es lat/lon; API-Maps CRS84 lon/lat.
**Veredicto CLI:** **viable en una petición**. Para una imagen por bbox, WMS GetMap es lo más rápido (27-30 ms) y ligero; WMTS/XYZ para teselas. Para ortofoto con composición automática por zoom, OGC API-Maps.

### Caso 7 — Ortofotos históricas disponibles para Madrid (`probes/ortho_07_historicas.py`)
**Clasificación: VERIFIED.**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://www.ign.es/wms/pnoa-historico?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0` | 200 | ~46 ms (exploración) | 117.321 B | XML | 42 capas: `PNOA2004`…`PNOA2024`, `pnoa10_*`, `OrtoExpeditaLIDAR2023-2025`, `OLISTAT`, `Nacional_1981-1986`, `Interministerial_1973-1986`, `AMS_1956-1957`, `infoVuelos`, estilos |
| `GET https://wms-fototeca.idee.es/fototeca?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0` | 200 | ~62 ms (exploración) | 214.140 B | XML | 181 nombres (incluye subcapas de color): `infoVuelos`, `ruizDeAlda_1929_30`, `anos30`…`anos70`, `americano_1956_57`, `interministerial_1973_86`, `nacional_1980_86` |
| `GetMap` `LAYERS=AMS_1956-1957&CRS=EPSG:4326&BBOX=40.40,-3.72,40.43,-3.68&WIDTH=512&HEIGHT=512&FORMAT=image/jpeg` | 200 | 31,1 ms | 82.988 B | image/jpeg | imagen histórica de Madrid |
| `GetMap` `LAYERS=PNOA2020` (mismo bbox, 512) | 200 | 367,6 ms | 118.146 B | image/jpeg | ortofoto PNOA 2020 |
| `GetMap` `LAYERS=Nacional_1981-1986` (mismo bbox, 512) | 200 | 30,9 ms | 1.819 B | image/jpeg | imagen devuelta (pequeña; probable zona sin datos/vacía en ese bbox) |
| `GetFeatureInfo` `LAYERS=infoVuelos&QUERY_LAYERS=infoVuelos&…&I=256&J=256&INFO_FORMAT=text/html` | 200 | 26,4 ms | 559 B | HTML | tabla: `PNOA 2023`, año 2023, resolución 0,25 m |

**Disponibilidad por año (Madrid, GetMap 128×128, `image/jpeg`, todos HTTP 200):**
- Imágenes > 1 KB (no vacías): **2006** 4.126 B, **2009** 3.653 B, **2011** 3.854 B, **2014** 3.201 B, **2017** 4.281 B, **2020** 3.341 B, **2023** 6.569 B.
- Respuestas de **379 B** (probable tesela vacía, no error): 2005, 2007, 2008, 2010, 2012, 2013, 2015, 2016, 2018, 2019, 2021, 2022, 2024.

**Límites:** WMS devuelve 200 incluso sin datos (379 B); comprobar tamaño o canal alfa. `infoVuelos` por GetFeatureInfo solo devolvió el vuelo más reciente en el punto (PNOA 2023 0,25 m), no un historial completo; para años concretos, consultar capas `PNOAxxxx` o la Fototeca.
**Veredicto CLI:** **viable en una petición por capa** (~30-370 ms). El CLI puede listar capas desde GetCapabilities, pedir `GetFeatureInfo infoVuelos` para "qué vuelo hay aquí" y ofrecer `--year` mapeando a `PNOA{year}`.

### Caso 8 — Localizar y descargar una muestra pequeña de MDT (`probes/mdt_08_descarga.py`)
**Clasificación: VERIFIED (WCS); API-Coverages no operativo (HTTP 500).**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://servicios.idee.es/wcs-inspire/mdt?SERVICE=WCS&REQUEST=GetCapabilities&VERSION=2.0.1` | 200 | 52,0 ms | 12.162 B | XML | 17 coberturas `Elevacion…` |
| `DescribeCoverage&coverageId=Elevacion25830_25` | 200 | 51,1 ms | 2.540 B | XML | ejes `x y`, paso 25 m, `nativeFormat=COG` |
| `GetCoverage&coverageId=Elevacion25830_25&subset=x(439800,440000)&subset=y(4474600,4474800)&format=image/tiff` | 200 | 62,1 ms | 584 B | image/tiff | 8×8 px (200×200 m a 25 m) |
| Igual `format=image/png` | 200 | 66,9 ms | 153 B | image/png | 8×8 px |
| `GetCoverage&coverageId=Elevacion25830_5&subset=x(439800,439900)&subset=y(4474600,4474700)&format=image/tiff` | 200 | 69,2 ms | 1.256 B | image/tiff | 20×20 px (100×100 m a 5 m) |
| Mismo 5 m con `x(430000,480000)&y(4400000,4500000)` | 400 | 48,2 ms | 597 B | XML | `Exception`: `width and height ... must be no more than MAXSIZE=4096` |
| `GET https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_25830_25_PB/coverage?f=json&bbox=439800,4474600,440000,4474800` | 500 | 85,1 ms | 265 B | HTML | 500 Internal Server Error |

**Límites:** WCS 2.0.1, ejes `x`/`y` (NO `E`/`N`), subconjuntos en EPSG:25830; máximo 4096×4096 px de salida. `GetCapabilities`/`DescribeCoverage` son XML; `GetCoverage` devuelve el ráster directamente (TIFF/PNG; también anuncia ASCII/JPEG/GIF). API-Coverages falla (500) con bbox.
**Veredicto CLI:** **viable en una petición** (~60 ms, tamaño mínimo de cientos de bytes). Muy adecuado para `ign mdt --bbox ... --res 5 --format tiff`. Documentar que si el bbox supera 4096 px hay que dividir o bajar resolución; usar WCS, no API-Coverages.

### Caso 9 — Localizar archivos LiDAR PNOA de una zona (`probes/lidar_09_archivos.py`)
**Clasificación: PARTIAL** — localización VERIFIED; descarga binaria bloqueada por verificación humana.

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `POST https://centrodedescargas.cnig.es/CentroDescargas/archivosSerie` (form: `codAgr=MOMDT`, `codSerie=LIDA3`, `numPagina=1`, `totalArchivos=545128`, `coordenadas={"type":"FeatureCollection","features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[-3.7038,40.4168]}}]}`) | 200 | 2.403,9 ms | 74.903 B | HTML | 1 ficha: `PNOA-2024-MAD-440-4475-H30-NPC02.LAZ`, `sec=12625326`, 69,39 MB |
| Mismo POST con `keySearch=Madrid` | 200 | 5.829,8 ms | 163.674 B | HTML | `totalArchivos=9953`, 20 filas/página, enlaces de página hasta 498; ej. `PNOA-2024-MAD-366-4452-H30-NPC02.LAZ` 75,57 MB |
| `GET https://centrodedescargas.cnig.es/CentroDescargas/detalleArchivo?sec=12625326` | 200 | 337,5 ms | 72.342 B | HTML | "LiDAR - 3ª Cobertura (2022-2025)", fichero `PNOA_2024_MAD_440-4475_H30_NPC02.LAZ`, 5 ptos/m², 69,39 MB, LAZ, ETRS89, unidad 1×1 km |
| `GET https://centrodedescargas.cnig.es/CentroDescargas/initDescargaDir?secuencial=12625326` | **403** | 43,7 ms | 154 B | HTML (nginx) | 403 Forbidden |
| `GET https://centrodedescargas.cnig.es/CentroDescargas/lidar-tercera-cobertura` | 200 | 8.825,0 ms | 229.529 B | HTML | contiene `recaptcha`, `navSignature`, `validarFormularioHumano`, `formDescargaDir` |

**Límites:** el listado se obtiene por POST de formulario (no hay API JSON documentada), 20 filas por página; para 9.953 resultados con `keySearch=Madrid` hay 498 páginas (botón/`numPagina`). La página de detalle usa nombres con `_` (`PNOA_2024_MAD_...LAZ`) mientras la tabla usa `-`. La descarga real exige reCAPTCHA + firma humana; `initDescargaDir` sin sesión de navegador devuelve 403 (no se intentó eludirlo).
**Veredicto CLI:** **parcialmente viable**. `ign lidar locate --lon -3.7038 --lat 40.4168` puede devolver la lista de ficheros y metadatos en una petición (~2,4 s), pero `ign lidar download` no puede ser una petición autónoma fiable: debe abrir el navegador / pedir al usuario que descargue, o aceptar un fichero ya descargado. Documentar claramente la limitación y no prometer descarga desatendida.

### Caso 10 — LiDAR recortado por bbox sin descargar la hoja completa (`probes/lidar_10_recorte_bbox.py`)
**Clasificación: UNAVAILABLE** para nube de puntos; alternativa ráster derivada VERIFIED.

- Catálogo de procesos (`api-processes`): 11 procesos, **ninguno de LiDAR** (lista completa en el script/salida).
- Catálogo `api-coverages.idee.es/collections`: 26 coberturas; **ninguna con "lidar"** en el id (solo elevación e inundación).
- No se encontró en el Centro de Descargas una opción de recorte por bbox de la nube de puntos; la unidad mínima de la 3ª cobertura es la tesela LAZ de **1×1 km** (caso 9), y descargarla requiere el formulario humano.

Alternativa verificada (ráster derivado de LiDAR, recortado por bbox):

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://wcs-mds.idee.es/mds?SERVICE=WCS&REQUEST=GetCapabilities&VERSION=2.0.1` | 200 | 45,5 ms | 8.702 B | XML | coberturas `mds05`, `mdsn_v025`, `mdsn_e025` |
| `DescribeCoverage&coverageId=mds05` | 200 | 61,1 ms | 2.510 B | XML | MDS 5 m |
| `GetCoverage&coverageId=mds05&subset=x(439800,440000)&subset=y(4474600,4474800)&format=image/tiff` | 200 | 102,3 ms | 3.656 B | image/tiff | ráster de superficie recortado (200×200 m) |
| `GetCoverage` MDT `Elevacion25830_5` mismo bbox | 200 | 64,1 ms | 3.656 B | image/tiff | ráster de terreno recortado |

**Veredicto CLI:** **no es viable recortar la nube de puntos LiDAR (LAZ) por bbox con los servicios públicos actuales**. Sí es viable obtener un ráster derivado (MDS/MDT) recortado vía WCS en una petición. Un comando `ign lidar clip` debería, como mucho, (a) listar las teselas LAZ que intersectan el bbox (caso 9) o (b) devolver el ráster WCS (MDS/MDT) y decirlo explícitamente.

### Caso 11 — Terremotos recientes en España (`probes/sismo_11_terremotos.py`)
**Clasificación: VERIFIED.**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://www.ign.es/ign/RssTools/sismologia.xml` | 200 | 29,6 ms | 9.174 B | `application/xml` (GeoRSS) | 14 `<item>`; canal "GeoRSS Sismología IGN"; últimos 10 días |

- Primer evento de la muestra: `-Info.terremoto: 17/12/2026 5:45:36`, magnitud 3.6, GOLFO DE CÁDIZ, `36.6133,-7.3834`, enlace al catálogo (`...detailTerremoto?evid=es2026yqbbc`).
- Campos por ítem: `title`, `link`, `description` (texto con magnitud, región, fecha y "lat,lon"), `guid`, `geo:lat`, `geo:long` (parseados como `lat`/`long`; también hay `georss:point` en el XML).
**Límites:** feed fijo de últimos 10 días, 14 eventos en la muestra; no hay paginación. El periodo/magnitud mínima no son parámetros del feed (habría que usar catálogo web u otro servicio).
**Veredicto CLI:** **viable en una petición GET** (~30 ms). `ign quakes [--min-mag] [--limit]` puede parsear el RSS y filtrar en cliente; advertir de que los datos son revisables y solo últimos 10 días.

### Caso 12 — Usos del suelo (SIOSE / CORINE) (`probes/suelo_12_siose.py`)
**Clasificación: VERIFIED** (CORINE vía servicios OGC/API; SIOSE vía catálogo de descargas; descarga binaria sujeta a reCAPTCHA como caso 9).

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://servicios.idee.es/wfs-inspire/ocupacion-suelo?SERVICE=WFS&REQUEST=GetCapabilities&VERSION=2.0.0` | 200 | 49,7 ms | 35.101 B | XML | tipos `lcv:LandCoverDataset`, `lcv:LandCoverUnit`, `elu:ExistingLandUseDataSet`, `elu:ExistingLandUseObject` |
| `GetFeature&TYPENAMES=lcv:LandCoverUnit&COUNT=1&BBOX=-3.72,40.40,-3.70,40.42,EPSG:4326&SRSNAME=EPSG:4326` | 200 | 45,4 ms | 3.778 B | GML 3.2.1 | 1 polígono; namespace `ES.SCNE.CLC` (CORINE Land Cover) |
| `GET https://api-features.idee.es/collections/landcoverunit/items?limit=1&bbox=-3.72,40.40,-3.70,40.42` | 200 | 996,0 ms | 2.863 B | JSON | `inspireid_namespace=ES.SCNE.CLC`, `inspireid_versionid=2017` |
| `GetCapabilities` WMS `ocupacion-suelo` | 200 | 42,4 ms | 21.712 B | XML | capas `LC.LandCoverSurfaces`, `LU.ExistingLandUse` |
| `GetMap` `LAYERS=LC.LandCoverSurfaces&CRS=EPSG:4326&BBOX=40.40,-3.72,40.43,-3.68&WIDTH=512&HEIGHT=512&FORMAT=image/jpeg` | 200 | 110,6 ms | 20.235 B | image/jpeg | mapa de ocupación del suelo de Madrid |
| `GET https://centrodedescargas.cnig.es/CentroDescargas/siose` | 200 | 674,9 ms | 232.484 B | HTML | `totalArchivos=144`, `codAgr=CASIG`, `codSerie=SIOSE`; formatos GeoPackage/GDB; listado AJAX 200 (162.602 B, 20 filas): p. ej. Andalucía 2014 GDB 516,91 MB / GeoPackage 880,11 MB |
| `GET https://centrodedescargas.cnig.es/CentroDescargas/corine-land-cover` | 200 | 1.362,2 ms | 186.789 B | HTML | `totalArchivos=10`, `codSerie=02113`; listado AJAX 200 (115.405 B, 10 filas): CORINE 1990-2018 GDB/GeoPackage (132,70-1.277,90 MB) |

**Límites:** el WFS/WMS/API-Features de ocupación del suelo sirven **CORINE Land Cover** (CLC 2017 en los ejemplos), no SIOSE. SIOSE se distribuye por comunidades autónomas en GeoPackage/GDB (144 ficheros); CORINE en 10 ficheros (toda España, 1990-2018). El listado se puede automatizar (POST a `archivosSerie`); la descarga binaria usa el mismo flujo con reCAPTCHA/firma humana que el caso 9 y no se descargó aquí.
**Veredicto CLI:** **viable en una petición para CORINE** (WFS/WMS/API Features). Para SIOSE/CORINE empaquetados, el CLI puede listar ficheros y tamaños automáticamente, pero la descarga requiere interacción humana o un mecanismo aparte.

### Caso 13 — Generar un mapa/imagen de una zona delimitada por coordenadas (`probes/mapa_13_getmap.py`)
**Clasificación: VERIFIED.**

| Petición | HTTP | Tiempo | Tamaño | Formato | Resultado |
|---|---|---|---|---|---|
| `GET https://www.ign.es/wms-inspire/ign-base?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS=IGNBaseTodo&STYLES=&CRS=EPSG:4326&BBOX=36.80,-2.50,36.88,-2.42&WIDTH=1024&HEIGHT=768&FORMAT=image/png` | 200 | 39,2 ms (se vieron hasta ~3,7 s en otra pasada) | 622.855 B | image/png | 1024×768 mapa base de Almería |
| `GET https://api-maps.idee.es/collections/IGNBaseTodo/map?f=png&bbox=-2.50,36.80,-2.42,36.88&width=1024&height=768&crs=http://www.opengis.net/def/crs/OGC/1.3/CRS84` | 200 | 3.380,6 ms | 663.045 B | image/png | 1024×768 mapa base de Almería |
| `GET https://www.ign.es/wms-inspire/pnoa-ma?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS=OI.OrthoimageCoverage&STYLES=&CRS=EPSG:4326&BBOX=37.00,-3.45,37.15,-3.30&WIDTH=1024&HEIGHT=768&FORMAT=image/jpeg` | 200 | 29,9 ms (hasta ~1,85 s en otra pasada) | 146.992 B | image/jpeg | 1024×768 ortofoto de Sierra Nevada |

**Límites:** WMS 1-4096 px; orden de bbox distinto según estándar (WMS 1.3 EPSG:4326 lat/lon; API-Maps CRS84 lon/lat). No se probó composición de etiquetas sobre ortofoto (solo capa `OI.OrthoimageCoverage`).
**Veredicto CLI:** **viable en una petición**. `ign map --bbox ... --layer ign-base|pnoa --size 1024x768 --format png` puede usar WMS (más rápido) o API-Maps como fallback. Verificar `Content-Type` de la respuesta porque WMS puede devolver XML con HTTP 200 si hay error.

---

## 4. Conclusión de viabilidad y recomendaciones para el CLI/MCP

1. **Núcleo viable en una sola petición sin autenticación:** elevación, perfil, transformación de coordenadas, estadísticas de área, límites administrativos, nomenclátor, geocodificación CartoCiudad, ortofotos actuales e históricas, MDT/MDS por WCS, CORINE, terremotos y mapas por bbox. Todos tardan entre ~30 ms y ~2,5 s por petición pequeña.
2. **Diseño recomendado de comandos:**
   - `ign elevation` → `POST api-processes/getElevation` con WKT (y `MULTIPOINT` para lotes). Mapear `-9999` a sin datos.
   - `ign profile` → `POST elevationProfile` con `MULTIPOINT` (coma+espacio), `distance`, `withCoord`.
   - `ign transform` → `POST coordinatesTransform` con array plano `[x,y]`; iterar en cliente. Considerar `pyproj` opcional para lotes.
   - `ign admin` / `ign toponym` → `api-features.ign.es` con filtros de propiedad (`nameunit`, `etiqueta`), `bbox`, `limit` bajo y paginación `next`; no usar `q` en namedplace.
   - `ign geocode` → CartoCiudad `find` (da coordenadas) y `candidates` para sugerencias.
   - `ign ortho` / `ign map` → WMS/WMTS (rápido) y OGC API-Maps; validar `Content-Type` y limitar dimensiones a 4096.
   - `ign mdt` / `ign mds` → WCS `GetCoverage` con `subset=x(...)&subset=y(...)`, recordar 4096 px de salida.
   - `ign quakes` → GeoRSS de sismología; parsear `geo:lat`/`geo:long` y `description`.
   - `ign landcover` → WFS/WMS/API Features de CORINE (no confundir con SIOSE).
   - `ign lidar locate` → POST de formulario a `archivosSerie`; advertir que la descarga LAZ requiere el flujo web con reCAPTCHA. No prometer `lidar clip`.
3. **Errores a manejar explícitamente:** HTTP 200 con `InvalidParameterValue` (api-processes), HTTP 200 con `ServiceExceptionReport` (WMS 4096), HTTP 200 con imagen vacía de 379 B (histórico), HTTP 400 con `ExceptionReport` (WCS 4096), HTTP 500/`NoApplicableCode` (API-Maps 5000), HTTP 500 de API-Coverages, HTTP 403 de `initDescargaDir`, y respuestas `-9999`.
4. **Limítrofes:** LiDAR crudo y descarga masiva CNIG no son un GET/POST único sin intervención humana. Cualquier MCP debe exponer esas operaciones como "listar" + "abrir/instruir descarga", no como descarga silenciosa.

---

## 5. Reproducibilidad

```bash
cd /home/ubuntu/workspace/proyectos/ign-cli
python3 probes/00_discovery.py            # catálogo de procesos/colecciones -> samples/00_catalog.json
python3 probes/elev_01_almeria.py         # caso 1
python3 probes/elev_02_perfil_sierra_nevada.py
python3 probes/admin_03_almeria_limites.py
python3 probes/geo_04_nomenclator_geocoder.py
python3 probes/crs_05_transform.py
python3 probes/ortho_06_madrid.py
python3 probes/ortho_07_historicas.py
python3 probes/mdt_08_descarga.py
python3 probes/lidar_09_archivos.py
python3 probes/lidar_10_recorte_bbox.py
python3 probes/sismo_11_terremotos.py
python3 probes/suelo_12_siose.py
python3 probes/mapa_13_getmap.py
```

- Resultados consolidados por caso: `samples/case01_results.json` … `samples/case13_results.json`.
- Respuestas de texto crudas (recortadas <45 KB): `samples/c0*_*.txt`; metadatos de cada respuesta: `samples/c0*_*.meta.json`; binarios: solo `.meta.json` (tamaño, MIME, magic, dimensiones).
- Scripts auxiliares: `probes/common.py` (peticiones, tiempos, muestras) y `probes/00_discovery.py` (catálogo).
- Los archivos de otros investigadores en `probes/`/`samples/` no forman parte de esta verificación y no se han modificado.
