# Prompt de implementación del MVP de `ign-cli`

> Pega todo este documento como tarea a un agente de programación (Codex, Claude Code, OpenCode…).
> Es autocontenido: incluye los endpoints verificados el 2026-12-17 y las trampas de cada servicio.
> No requiere leer la investigación previa.

---

## Tu tarea

Construye **`ign-cli` v0.1** desde cero en un repositorio nuevo (directorio de trabajo
`ign-cli/`): una CLI en **Python ≥3.11** para consultar los servicios del IGN, CNIG e IDEE desde la
terminal y desde agentes de IA. Licencia **MIT**. Sin cuenta, sin claves, sin telemetría, solo lectura.
Nada de descargas masivas ni de automatizar formularios con CAPTCHA.

Dependencias del núcleo: **solo `click` y `httpx` + biblioteca estándar**. Opcionales en extras:
`[geo]` (pyproj, shapely), `[dev]` (pytest, respx, ruff, mypy). **Prohibido** en el núcleo:
geopandas, rasterio, gdal, pdal, owslib, typer, pydantic, rich.

### Entrega

1. Paquete instalable (`pyproject.toml` con PEP 621, `src/ign_cli/`), `ign` como entry point.
2. Comandos: `elevation`, `profile`, `transform`, `bounds`, `toponym`, `geocode`, `map`, `ortho`,
   `quakes`, `dem`. (Si el tiempo aprieta: los 5 primeros + `map` y `quakes`; ver «Orden»).
3. Tests sin red (fixtures reales recortados) + un test `live` por comando tras `IGN_CLI_LIVE=1`.
4. README (instalación, comandos con ejemplo real, códigos de salida, límites, atribución, "no oficial"),
   CHANGELOG.md, LICENSE (MIT), AGENTS.md (convenciones del repo).
5. CI de GitHub Actions: ruff, mypy, pytest (3.11, 3.12, 3.13 en Linux; 3.12 en macOS), build.
6. Sin commits a `main` ajenos, sin publicación: deja el repo local y el CI listo para publicar.

---

## Contrato común (obligatorio)

- **stdout**: un único documento JSON por invocación (o NDJSON con `--format ndjson`). Nada de logs.
- **stderr**: errores y diagnósticos. En error, siempre un JSON:
  `{"error":{"code":"...","message":"...","detail":"...","hint":"...","upstream":{"http_status":…,"service":"…"}}}`
- Envoltorio de éxito:
  `{"command":"<cmd>","ok":true,"results":[…],"meta":{"source":"…","attribution":"…","retrieved_at":"ISO-8601","cached":false,"elapsed_ms":0}}`
- `attribution` **obligatoria** en toda respuesta con datos. Textos literales (CC BY 4.0):
  - PNOA: `"PNOA 2023 CC-BY 4.0 scne.es"` (usa el año de la capa/edición que pidas).
  - MDT/MDS/LiDAR: `"MDT25-cob2 CC-BY 4.0 scne.es"`, `"LiDAR-PNOA-cob3 CC-BY 4.0 scne.es"` según producto; si no estás seguro del literal de un producto, usa `"CC-BY 4.0 scne.es"` y anota el producto en `meta.source`.
  - Complementariamente: `"Fuente: Instituto Geográfico Nacional (IGN) / Centro Nacional de Información Geográfica (CNIG)"`.
- **Códigos de salida**: 0 OK · 1 interno · 2 uso · 3 sin datos/no encontrado · 4 red/timeout ·
  5 error del servicio (HTTP 5xx **o HTTP 200 con error dentro**) · 6 bloqueado/limitado (403/429
  agotado) · 7 la API cambió (JSON/XML sin los campos esperados, Content-Type inesperado) · 130 Ctrl-C.
- Opciones globales: `--format json|pretty|ndjson`, `--out PATH`, `--timeout`, `--retries`,
  `--no-cache`, `--cache-dir`, `--provenance`, `--dry-run`, `--crs`, `-q/-v`, `--version`.
- Caché en `$XDG_CACHE_HOME/ign-cli` (o `~/.cache/ign-cli`): `sha256(method+url+params ordenados)`,
  TTL: elevación/perfil/límites/topónimos 30 d; geocode 7 d; imágenes 7 d; terremotos 5 min; errores
  nunca. Escritura atómica.
- Cortesía: timeout 30 s, 2 reintentos (1,2,4 s) solo en 429/502/503/504/timeout, respetar
  `Retry-After`, pausa 0,4 s entre páginas, UA `ign-cli/<v> (https://github.com/<autor>/ign-cli)`.
- `--dry-run`: imprime método, URL y estimación de tamaño; no hace la petición.

---

## Endpoints verificados y trampas (copia exacta de lo probado el 2026-12-17)

### 1. Elevación → OGC API Processes (síncrono, JSON, sin clave)

`POST https://api-processes.idee.es/processes/getElevation/execution` con `Content-Type: application/json`:

```json
{"inputs":{"geom":"POINT(-2.46 36.84)","formato":"wkt","crs":4326,"withCoord":true}}
```

Respuesta 200: `{"id":"GetElevacion","values":[17.26099967956543]}`.
Con `withCoord:true` (y `outputFormat:"array"`): `{"values":[[-2.46,36.84,17.26]]}`.
- **Trampas**: (a) `geom` **tiene que ser WKT** (`formato:"wkt"`); con GeoJSON responde **HTTP 200**
  con `{"code":"InvalidParameterValue","description":"Error updating job"}` → mapea a código 5.
  (b) Para lotes: `MULTIPOINT(-2.46 36.84, -2.45 36.85)` — **coma y espacio**; los puntos van en
  orden `lon lat`. (c) Fuera de cobertura devuelve `-9999` → `elevation_m:null, status:"out_of_coverage"`
  (código 0 si el resto OK; código 3 si todos fuera). (d) No admite polígonos.
- 50 puntos en una sola petición tardó ~1,7 s y 1.428 B.

### 2. Perfil de elevación

`POST https://api-processes.idee.es/processes/elevationProfile/execution`:

```json
{"inputs":{"geom":"MULTIPOINT(-3.3960 37.0945, -3.3661 37.0558)","formato":"wkt","distance":100,"withCoord":true,"withDistances":true}}
```

Respuesta 200: `{"id":...,"crs":...,"values":[[lon,lat,z],...],"distancias_sub":[...]}`. 52 puntos en ~1,5 s.
- **Trampas**: `LINESTRING` **no** se acepta (error lógico con HTTP 200). Usa `MULTIPOINT` con los dos
  extremos; `distance` en metros (defecto 20; mínimo anunciado 5; usa 50-100 por defecto en la CLI).
  En tramos muy cortos (<400 m) el servidor puede devolver solo 2 puntos aunque pidas `distance` menor:
  no es un error, emítelo tal cual y anótalo en `meta`.

### 3. Transformación de coordenadas

`POST https://api-processes.idee.es/processes/coordinatesTransform/execution`:

```json
{"inputs":{"points":[-2.46,36.84],"source":4326,"target":25830}}
```

Respuesta 200: `{"x":548147.7641124295,"y":4077259.332001252}`.
- **Trampas**: `points` es **un array plano `[x,y]`**, un solo punto por petición. Un array de pares o
  un string → HTTP 200 con `InvalidParameterValue`. Para lotes, itera (y pausa); `--bulk` con pyproj
  solo si el extra `[geo]` está instalado.

### 4. Estadísticas de elevación por bbox

`POST .../processes/simplifiedStatistics/execution` con `{"inputs":{"bbox":[-2.47,36.83,-2.45,36.85]}}`
(bbox lon,lat,lon,lat) → `{"min":…,"max":…,"avg":…,"std":…}` (2,5 s en la prueba).

### 5. Límites administrativos → OGC API Features (IGN)

`GET https://api-features.ign.es/collections/administrativeunit/items?nameunit=Almería&limit=5`
Respuesta GeoJSON FeatureCollection. Con `bbox=minlon,minlat,maxlon,maxlat&limit=5`.
- **Trampas**: (a) `nameunit=Almería` devuelve **2** features (provincia y municipio): desambigua con
  `--level` mirando `nationallevelname`/propiedades; (b) las geometrías son enormes (3,76 MB para 2
  features): por defecto **no** las incluyas en la salida (solo propiedades); `--geometry` las pide.
  Para implementarlo, pide con `limit` y recorta la geometría en cliente si no es `--geometry`
  (no existe `skipGeometry`); (c) paginación: sigue `links` con `rel="next"` (lleva `offset=`);
  (d) **nunca** `limit` grande: `limit=10000` devolvió 1,19 GB; usa 50-100. `limit=5` ya trae
  geometría completa, así que para `--no-geometry` usa primero WFS? No: es más simple aceptar el peso
  con `limit` bajo (≤5) o usar WFS `PROPERTYNAME`. Documenta el límite practicado.
- `administrativeboundary` (municipios/provincias/CCAA) es la otra colección útil; `namedplace` el
  nomenclátor; `nuc`, `opob` núcleos y poblaciones.
- Colecciones de `api-features.ign.es`: administrativeboundary, administrativeunit, namedplace, nuc,
  opob, sin_toponimo, red_ergnss, red_nap, red_regente, red_roi, red_mareografos.

### 6. Topónimos → Nomenclátor

`GET https://api-features.ign.es/collections/namedplace/items?etiqueta=Sierra%20Nevada&limit=5`
- **Trampas**: el parámetro libre `q=` **se ignora** (devuelve el primer elemento de la colección,
  p. ej. Cabo Ortegal). Usa **`etiqueta=`** (parece coincidencia exacta: «Sierra» devuelve «Sierra»,
  no «Sierra Nevada»). `nombre=` produce HTTP 500. `bbox=` funciona. Propiedades: `etiqueta`, `tipo`,
  `codigo_ngbe`, `fuente`, `fecha`. Si `etiqueta=` no da nada, sugiere al usuario usar `geocode` o
  probar `bbox`.

### 7. Geocodificación → CartoCiudad (heredada, JSON, sin clave)

- `GET https://www.cartociudad.es/geocoder/api/geocoder/find?q=Puerta%20del%20Sol,%20Madrid`
  → resultado con `lat=40.41688`, `lng=-3.70339`, `geom=MULTILINESTRING(...)`, `province`, `muni`, etc.
- `GET https://www.cartociudad.es/geocoder/api/geocoder/candidates?q=Almería&limit=3` → sugerencias;
  **en resultados `poblacion` puede venir `lat=0.0, lng=0.0, geom=null`**: no los presentes como
  coordenada válida (marca `coords:null`).
- `GET https://www.cartociudad.es/geocoder/api/geocoder/reverseGeocode?lat=40.41688&lon=-3.70339`.
- Preferente: usa `find` para dirección completa y `candidates` para sugerencias.

### 8. Mapa / ortofoto → WMS (y WMTS)

`GET https://www.ign.es/wms-inspire/ign-base?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=IGNBaseTodo&STYLES=&CRS=EPSG:4326&BBOX=36.80,-2.50,36.88,-2.42&WIDTH=1024&HEIGHT=768&FORMAT=image/png`
- **Trampas**: (a) WMS 1.3 con `EPSG:4326` espera **BBOX lat,lon,lat,lon** (la CLI recibe siempre
  `minlon,minlat,maxlon,maxlat` y adapta internamente — cuidado); (b) `WIDTH`/`HEIGHT` **1..4096**:
  si te pasas responde **HTTP 200 con XML `ServiceExceptionReport`** (detéctalo: Content-Type XML o
  cuerpo que empieza por `<`); (c) capas: `ign-base` → `IGNBaseTodo`; PNOA actual
  `https://www.ign.es/wms-inspire/pnoa-ma` → `OI.OrthoimageCoverage`; históricos
  `https://www.ign.es/wms/pnoa-historico` → `PNOA2004`…`PNOA2024`, `AMS_1956-1957`, `OLISTAT`,
  `Nacional_1981-1986`, etc.; usa `GetCapabilities` para listar (117 KB, 42 capas).
- `ortho --year YYYY` → capa `PNOA{YYYY}`; años sin datos devuelven **HTTP 200 con un JPEG de ~379 B**:
  si el tamaño es <1.000 B -> `available:false` y código 3 si no hay nada.
- WMTS actual: `https://www.ign.es/wmts/pnoa-ma` (`LAYER=OI.OrthoimageCoverage`, `TILEMATRIXSET=GoogleMapsCompatible`,
  `TILEMATRIX`, `TILEROW` crece al sur, `TILECOL`); XYZ equivalente:
  `https://tms-pnoa-ma.idee.es/1.0.0/pnoa-ma/{z}/{x}/{-y}.jpeg` (misma tesela). No es necesario para el MVP.
- API-Maps (`https://api-maps.idee.es/collections/OI.OrthoimageCoverage/map?f=png&bbox=lon,lat,lon,lat&width=&height=&crs=http://www.opengis.net/def/crs/OGC/1.3/CRS84`)
  funciona pero falla a 5000 px (HTTP 500); úsalo solo como alternativa documentada.

### 9. MDT/MDS → WCS 2.0.1 (GeoTIFF/PNG)

`GET https://servicios.idee.es/wcs-inspire/mdt?SERVICE=WCS&REQUEST=GetCoverage&VERSION=2.0.1&coverageId=Elevacion25830_25&subset=x(439800,440000)&subset=y(4474600,4474800)&format=image/tiff`
→ TIFF de 8×8 px (200×200 m a 25 m), 584 B, ~62 ms.
- **Trampas**: (a) ejes **`x`/`y` en metros (EPSG:25830)**, no `E`/`N` ni lat/lon; (b) si `x`/`y` no
  están en 25830 hay que reproyectar el bbox (usa pyproj si está el extra o pide `--crs 25830`);
  (c) coberturas: `Elevacion25830_{5,25,200,500,1000}`, `Elevacion4258_*`, `Elevacion4326_1000`,
  `Elevacion4083_*`; lista real con `GetCapabilities`; (d) máximo **4096×4096 px** de salida: error
  **HTTP 400** con `ExceptionReport` (calcúlalo antes: `(maxx-minx)/res`); (e) MDS:
  `https://wcs-mds.idee.es/mds` coberturas `mds05`, `mdsn_v025`, `mdsn_e025`.
- `api-coverages.idee.es` **no se usa**: `GetCoverage` con bbox devuelve HTTP 500.

### 10. Terremotos → GeoRSS

`GET https://www.ign.es/ign/RssTools/sismologia.xml` (9.174 B; ~30 ms; últimos 10 días; 14 items).
- Campos por `<item>`: `title`, `link`, `description` (texto con magnitud, región y «lat,lon»),
  `geo:lat`/`geo:long` y/o `georss:point`. Parsea `time` del `<description>` o `<pubDate>`; magnitud
  de la descripción. `--min-mag` y `--limit` se filtran en cliente (el feed no admite parámetros).

### 11. LiDAR y Centro de Descargas (NO en el MVP; solo documéntalo)

- `POST https://centrodedescargas.cnig.es/CentroDescargas/archivosSerie` (form: `codAgr=MOMDT&codSerie=LIDA3&numPagina=1&totalArchivos=545128&coordenadas=<GeoJSON>`)
  → HTML con 20 filas/página (fixture real: `PNOA-2024-MAD-440-4475-H30-NPC02.LAZ`, `sec=12625326`, 69,39 MB).
- La descarga real exige **reCAPTCHA v3 + firma en cliente**; `GET /CentroDescargas/initDescargaDir?secuencial=…` → **403**.
  No intentes eludirlo. En el README de v0.1: LiDAR = «localizar sí (v0.2), descargar no automatizable».
- No existe servicio de LiDAR recortado por bbox (solo MDT/MDS por WCS).

---

## Comandos a implementar (v0.1)

| Comando | Argumentos | Salida `results` |
|---|---|---|
| `elevation` | `--lat --lon` o `--points FILE.geojson` o `--bbox + --stats` | `[{"lat":..,"lon":..,"elevation_m":..,"status":"ok"}]` |
| `profile` | `--from LAT,LON --to LAT,LON [--distance M]` | `[{"dist_m":0,"lat":..,"lon":..,"elevation_m":..},…]` |
| `transform` | `--from EPSG --to EPSG X Y` o `--stdin` | `{"x":..,"y":..,"from":4326,"to":25830}` |
| `bounds` | `--name TEXTO [--level municipio\|provincia\|comunidad] [--geometry] [--max-features N]` | `[{"name":..,"level":..,"id":..,"national_code":..}]` |
| `toponym` | TEXTO [--limit N] | `[{"label":..,"type":..,"ngbe_code":..,"lon":..,"lat":..}]` |
| `geocode` | TEXTO [--candidates] o `--reverse LAT LON` | `[{"address":..,"lat":..,"lon":..,"municipality":..,"province":..}]` |
| `map` | `--bbox L,L,L,L [--layer ign-base\|ortofoto\|historico] [--size WxH] [--format png\|jpeg] --out F` | `[{"file":..,"bytes":..,"width":..,"height":..,"content_type":..}]` |
| `ortho` | `--bbox … [--year YYYY \| --list-years] --out F` | como `map` (+ `available`) |
| `quakes` | `[--min-mag M] [--limit N] [--last Nd]` | `[{"time":..,"magnitude":..,"place":..,"lat":..,"lon":..,"url":..}]` |
| `dem` | `--bbox … [--res 5\|25\|200] [--product mdt\|mds] --out F.tif` | `[{"file":..,"bytes":..,"coverage":..,"format":"image/tiff"}]` |

Validaciones: `--bbox minlon,minlat,maxlon,maxlat` con min<max y lon∈[-18,5], lat∈[27,44] (avisa fuera
de España: los servicios no cubren ni Canarias/ultramar igual, no lo bloquees si no lo sabes).
`--from/--to` con LAT,LON; documenta el orden en la ayuda con ejemplo. `--lat/--lon` separados.

## Pruebas exigidas

- `tests/fixtures/` con respuestas reales recortadas (JSON de los 10 casos, XML de error WMS, XML de
  error WCS, JPEG de 379 B, GeoRSS, GeoJSON de features, respuesta de CartoCiudad, GetCapabilities
  recortado). Fecha en el nombre del fixture.
- Cada adaptador: un test por trampa (WKT/GeoJSON, -9999, MULTIPOINT, [x,y], limit/offset, BBOX
  lat/lon en WMS, 4096, tesela vacía, Content-Type XML con 200, 400 WCS, GeoRSS).
- Comandos con `CliRunner`: JSON de stdout válido, códigos 0/2/3/4/5/6/7, error en stderr, `--out`
  escribe fichero y no lo imprime, `--dry-run` no llama a la red, caché hit/miss (TTL con reloj
  inyectado), `attribution` presente en toda respuesta con datos.
- `tests/live/` con `@pytest.mark.live`: un test por comando real; correr solo con `IGN_CLI_LIVE=1`
  y máximo 15 peticiones; no en CI de PR.
- `pytest -q` sin red debe pasar en <15 s.

## Criterios de aceptación (definición de hecho)

1. `pip install -e .` en un venv limpio instala solo click+httpx (+stdlib).
2. `ign --help` y `ign <cmd> --help` con ejemplos; `ign --version`.
3. Los 10 comandos devuelven JSON con envoltorio y `meta.attribution`.
4. `pytest` verde sin red; `IGN_CLI_LIVE=1 pytest -m live` verde con límite de peticiones.
5. `ruff check .` y `mypy src` sin errores; CI definido y verde en local con `act` o ejecución manual.
6. README completo: qué es, qué no es, instalación (uvx/pipx/pip), tabla de comandos y ejemplos,
   límites de cada servicio (4096 px, `q` ignorado, WKT, etc.), códigos de salida, atribución CC BY 4.0,
   aviso de proyecto no oficial, y "LiDAR: localizar en v0.2, sin descarga automatizada".
7. Ningún `secret`, ningún `.env`, ningún dato personal en el repo; sin dependencias pesadas.

## Orden de trabajo si hay prisa

1. Esqueleto (`pyproject`, `cli.py`, `output.py`, `errors.py`, `http.py`) + `elevation` + tests (la
   base de todo). 2. `profile` + `transform` + `toponym` + `bounds`. 3. `geocode`. 4. `map` + `ortho`.
5. `quakes` + `dem`. 6. README/CHANGELOG/CI. 7. Tests live. 8. Revisión final de códigos y atribución.

No hagas: MCP, LiDAR, descargas del CNIG, `--concurrency`, port TypeScript, publicación en PyPI.
Eso es v0.2/v1.0.
