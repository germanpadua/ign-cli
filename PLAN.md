# PLAN — `ign-cli` (v0.1 MVP)

**Fecha:** 2026-12-17  
**Estado:** Fases 0–6 completadas (MVP v0.1 listo en local). Sin publicación ni PRs.

---

## 1. Nota sobre la estructura del repositorio

El directorio `~/workspace/proyectos/ign-cli-research/` no existía como carpeta separada: los 11 documentos de investigación, 42 scripts en `probes/` y 133 muestras en `samples/` ya se encontraban en `~/workspace/proyectos/ign-cli/` (commit `56f44eb`).

Por ello, **toda la investigación previa se mantiene intacta** en este mismo repositorio y el código del proyecto (`src/ign_cli/`, `tests/`, `pyproject.toml`, `LICENSE`, `NOTICE`, `PLAN.md`) se añade de forma estrictamente aditiva sin modificar ni borrar ningún fichero de investigación.

---

## 2. Auditoría crítica independiente y re-verificación (2026-12-17)

### 2.1 Re-ejecución independiente de sondas clave

El 2026-12-17 se re-ejecutaron de forma independiente (solo lectura, `User-Agent: ign-cli-audit/0.1`) las sondas principales contra los servicios oficiales:

| Servicio / prueba | HTTP | Tiempo | Tamaño | Resultado observado |
|---|---|---|---|---|
| `api-processes` `getElevation` (`POINT(-2.46 36.84)`, WKT) | 200 | ~1.8 s | 77–139 B | `17.261 m`; primer intento cerró conexión (`RemoteDisconnected`) y reintento OK |
| `api-processes` `getElevation` (`POINT(0 0)`, fuera de cobertura) | 200 | 63 ms | 65 B | `{"id":"GetElevacion","values":[-9999]}` |
| `api-processes` `getElevation` (GeoJSON) | 200 | 60 ms | 80 B | `{"code":"InvalidParameterValue","description":"Error updating job"}` |
| `api-processes` `elevationProfile` (Sierra Nevada `MULTIPOINT`) | 200 | 1.37 s | 6,684 B | 52 puntos; primer intento `RemoteDisconnected` y reintento OK |
| `api-processes` `coordinatesTransform` (4326 → 25830) | 200 | 77 ms | 58 B | `{"x":548147.7641124295,"y":4077259.332001252}` |
| `api-features.ign.es` `administrativeunit?nameunit=Almería` | 200 | 292 ms | 3,761,300 B | 2 features con geometría completa (3.76 MB) |
| `api-features.ign.es` `administrativeunit` + `skipGeometry=true` | 200 | 48 ms | **2,289 B** | **Reducción 1,643×** de tamaño y 6× de latencia (`geometry: null`) |
| `api-features.ign.es` `namedplace?etiqueta=Sierra Nevada` | 200 | 50 ms | 4,276 B | 5 features con `etiqueta`, `tipo`, `codigo_ngbe` |
| WMS `ign-base` (`IGNBaseTodo`, 512×512 PNG) | 200 | 2.54 s | 216,070 B | PNG válido (`89504e47...`) |
| WMS `pnoa-ma` (5000×5000 JPEG) | **200** | 35 ms | 477 B | `text/xml`: `<ServiceExceptionReport>` (`1..4096 px`) |
| WMS `pnoa-ma` (256×256 JPEG) | 200 | 297 ms | 19,764 B | JPEG válido (`ffd8ffe0...`) |
| WMS `pnoa-historico` `PNOA2020` vs `PNOA2022` (128×128 JPEG) | 200 | 121 / 87 ms | 3,341 B / **379 B** | `PNOA2020` con datos; `PNOA2022` tesela vacía de 379 B |
| WCS `Elevacion25830_25` (`GetCoverage` 200×200 m) | 200 | 50 ms | 584 B | GeoTIFF 8×8 px (`49492a00...`) |
| GeoRSS `sismologia.xml` | 200 | 18 ms | 9,174 B | XML válido con eventos recientes |

### 2.2 Contradicciones, supuestos incorrectos y simplificaciones detectadas

1. **`skipGeometry=true` SÍ existe en `api-features.ign.es` (pygeoapi 0.20.0):**
   La investigación afirmaba que no existía `skipGeometry` y proponía descargar los 3.76 MB de `administrativeunit` para recortar la geometría en cliente. La prueba empírica demuestra que `skipGeometry=true` funciona en `api-features.ign.es` y reduce la respuesta de `Almería` de **3,761,300 B** a **2,289 B** (1,643× menor). `bounds` debe enviar `skipGeometry=true` por defecto salvo cuando el usuario pida `--geometry`.
2. **Cierres de conexión intermitentes en `api-processes.idee.es` (`RemoteDisconnected`):**
   Observados en 2 peticiones consecutivas (`getElevation` y `elevationProfile` fallaron en 35–69 ms y respondieron 200 en el reintento). Dado que todos los comandos de `ign-cli` son de **solo lectura**, `http.py` debe reintentar también ante `httpx.RemoteProtocolError`, `httpx.ConnectError` y `httpx.ReadTimeout` incluso en `POST`, enviando siempre `Accept: application/json`.
3. **Inconsistencia de esquema JSON en `CLI_SPEC.md`:**
   El contrato general define `{command, ok, results, meta}`, pero los ejemplos de `profile`, `transform` y `quakes` usaban claves raíz distintas (`profile`, `x/y`, `events`). Decisión: **un único envoltorio estricto** `{command, ok, results, meta}` en los 9 comandos (en `results` siempre una lista de objetos homogéneos).
4. **Inconsistencia de orden de coordenadas:**
   Se estandariza explícitamente:
   - `--bbox`: siempre `minlon,minlat,maxlon,maxlat` (estándar OGC/GeoJSON), convertido internamente a `minlat,minlon,maxlat,maxlon` para WMS 1.3 con `CRS=EPSG:4326`.
   - `--lat` y `--lon` separados en `elevation`.
   - `--from` / `--to`: `LAT,LON` en `profile` (documentado con ejemplo y validación de rango España como aviso no bloqueante).
   - `transform`: argumentos `X Y` coincidiendo con `[x, y]` del servicio; salida JSON con claves nombradas (`x`, `y`, `from_crs`, `to_crs`).
5. **Contradicción de caché y reintentos entre `LICENCIAS.md` y `CLI_SPEC.md`:**
   Se unifica: timeout 30 s por defecto, 2 reintentos (3 intentos totales) con backoff `1 s, 2 s, 4 s` respetando `Retry-After`, pausa de cortesía `0.5 s` en paginación/lotes. Caché XDG para respuestas JSON/XML (30 d elevación/perfil/límites/topónimos, 24 h `GetCapabilities`, 5 min `quakes`, 0 errores); las descargas binarias con `--out` no entran en la caché JSON y usan escritura atómica (`temp + os.replace`).
6. **Solape con la PR #313 de Reforma Digital (CartoCiudad):**
   Verificado vía `gh` el 2026-12-17: la PR #313 (`feat(mcp): añade el servidor MCP de CartoCiudad (geocodificación del IGN)`) sigue `OPEN` y `MERGEABLE`. Posponer `geocode` (CartoCiudad) en v0.1 evita duplicar trabajo y fricción con Reforma Digital.
7. **Simplificaciones para evitar overengineering:**
   - Omitir `config.toml` en v0.1: solo variables de entorno (`IGN_CLI_*`) y flags CLI.
   - `--format pretty` = JSON indentado (`indent=2`, legible para humanos y válido como JSON), sin motor de tablas ASCII.
   - Sin extras `[geo]`, `[lidar]` ni `[mcp]` en v0.1; únicamente `click` + `httpx` + stdlib.

### 2.3 Requisitos actuales de Reforma Digital (`clis/README.md`)

Comprobado directamente en `samuelcorsan/reforma-digital` (`clis/README.md`, `HEAD` `f815adf`):
- Licencia compatible con **MIT**.
- Salida **JSON** en cada orden y códigos de salida estables.
- Documentar si requiere cuenta (no: anónimo) y acciones que cambian algo (no: solo lectura).
- Orden `mcp` preferida para integración local (planificada para v1.0, tras validar la CLI).
- Revisar solapes con `packages/` (Catastro en `packages/mcp` y CartoCiudad en PR #313).
- Acordar previamente con los mantenedores antes de abrir PR en `reforma-digital`.

### 2.4 Disponibilidad del nombre del paquete (2026-12-17)

- **PyPI `ign-cli`**: HTTP `404` → **Disponible**.
- **PyPI `ign`**: HTTP `200` → Ocupado (no usar).
- **npm `ign-cli`**: HTTP `404` → **Disponible**.

---

## 3. Alcance definitivo del MVP (v0.1)

### 3.1 Prioridad 1 (Núcleo obligatorio — 5 comandos)
1. `elevation` — Altitud de punto(s) o estadísticas por bbox (`api-processes`: `getElevation`, `simplifiedStatistics`).
2. `profile` — Perfil de elevación entre dos puntos (`api-processes`: `elevationProfile`).
3. `bounds` — Límites administrativos por nombre o bbox (`api-features.ign.es`: `administrativeunit`, con `skipGeometry=true` por defecto y `--geometry` opcional).
4. `ortho` — Ortofoto PNOA actual o histórica por año + listado de años (`wms-inspire/pnoa-ma`, `wms/pnoa-historico`, detección de tesela vacía ~379 B).
5. `map` — Imagen de mapa base u ortofoto por bbox (`wms-inspire/ign-base`, `wms-inspire/pnoa-ma`, validación `1..4096 px` y `Content-Type`).

### 3.2 Prioridad 2 (Evaluados e incluidos por coste marginal mínimo — 4 comandos)
6. `transform` — Transformación de coordenadas entre CRS (`api-processes`: `coordinatesTransform`). Reutiliza `adapters/processes.py` (~40 líneas) y además habilita convertir `--bbox` EPSG:4326 → EPSG:25830 en `dem` sin añadir `pyproj`.
7. `search` — Búsqueda de topónimos en el Nomenclátor Geográfico Básico de España (`api-features.ign.es/collections/namedplace` con `etiqueta=` y `bbox=`). Reutiliza `adapters/features.py` (~50 líneas) y evita el solape de CartoCiudad (PR #313).
8. `dem` — Descarga de recorte MDT/MDS en GeoTIFF/PNG (`servicios.idee.es/wcs-inspire/mdt` y `wcs-mds.idee.es/mds`). Comparte cálculo previo de dimensiones (`<=4096 px`), validación XML de error y escritura atómica con `map`/`ortho`.
9. `quakes` — Terremotos recientes de últimos 10 días (`www.ign.es/ign/RssTools/sismologia.xml`). Un único `GET` + `xml.etree.ElementTree` de stdlib (~70 líneas).

### 3.3 Pospuesto explícitamente (fuera de v0.1)
- Servidor MCP (`ign mcp` / port TypeScript).
- Geocodificación de CartoCiudad (`geocode`).
- LiDAR avanzado (`lidar locate`, scraping del Centro de Descargas, `laspy`).
- `landcover` (CORINE/SIOSE), `datasets` (catálogos CSW/ATOM).
- Extras pesados (`pyproj`, `shapely`, `rasterio`, `geopandas`, `gdal`, `pdal`).
- Concurrencia paralela (`--concurrency`), `config.toml`, publicación en PyPI/GitHub/Reforma Digital.

### 3.4 Tabla resumen de comandos v0.1

| Comando | Entrada principal | Adaptador / endpoint | Salida `results` |
|---|---|---|---|
| `elevation` | `--lat --lon` \| `--points FILE.geojson` \| `--bbox + --stats` | `processes.py` (`getElevation` / `simplifiedStatistics`) | `[{"lat","lon","elevation_m","status"}]` o `[{"min","max","avg","std","bbox"}]` |
| `profile` | `--from LAT,LON --to LAT,LON [--distance M]` | `processes.py` (`elevationProfile`) | `[{"dist_m","lat","lon","elevation_m"}]` |
| `bounds` | `--name TEXTO` \| `--bbox` `[--level] [--geometry] [--max-features N]` | `features.py` (`administrativeunit`) | `[{"id","name","level","national_code","bbox"?,"geometry"?}]` |
| `ortho` | `--bbox ... [--year YYYY \| --list-years] [--size WxH] [--image-format jpeg\|png] --out F` | `maps.py` (`pnoa-ma` / `pnoa-historico`) | `[{"file","bytes","width","height","layer","year"?,"content_type"}]` (sin cobertura → código `3`) |
| `map` | `--bbox ... [--layer ign-base\|pnoa] [--size WxH] [--image-format png\|jpeg] --out F` | `maps.py` (`ign-base` / `pnoa-ma`) | `[{"file","bytes","width","height","layer","content_type"}]` |
| `transform` | `--from EPSG --to EPSG -- X Y` | `processes.py` (`coordinatesTransform`) | `[{"x","y","from_crs","to_crs"}]` (3 dec. metros / 6 dec. grados) |
| `search` | `TEXTO` \| `--bbox` `[--limit N]` | `features.py` (`namedplace` vía `etiqueta=`) | `[{"id","label","type","ngbe_code","lon","lat"}]` |
| `dem` | `--bbox ... [--crs 4326\|25830] [--product mdt\|mds] [--res 5\|25\|200] --out F.tif` | `wcs.py` (`wcs-inspire/mdt`, `wcs-mds/mds`) | `[{"file","bytes","coverage","width","height","format"}]` |
| `quakes` | `[--min-mag M] [--limit N] [--last Nd]` | `sismologia.py` (`sismologia.xml`) | `[{"time","magnitude","place","lat","lon","url"}]` |

---

## 4. Decisiones arquitectónicas

- **Runtime y dependencias:** Python `>=3.11`. Núcleo con **solo `click>=8.1` y `httpx>=0.27`** + stdlib. Sin LLMs internos, sin claves, sin telemetría, sin infraestructura propia.
- **Contrato de salida y errores:**
  - `stdout`: un único JSON `{command, ok, results, meta}` (o líneas NDJSON por elemento de `results` con `--format ndjson`, incluyendo `attribution` en cada línea).
  - `stderr`: errores siempre en JSON `{"error":{"code","message","detail","hint","upstream"}}`.
  - Códigos de salida estables: `0` OK · `1` interno · `2` uso · `3` sin datos · `4` red/timeout · `5` error upstream (HTTP 5xx o HTTP 200 con error lógico/XML) · `6` bloqueado/limitado (403/429) · `7` cambio de esquema/Content-Type inesperado · `130` Ctrl-C.
- **Validación semántica HTTP (`http.py`):**
  - `expect_json`: rechaza HTML/XML o JSON con `code="InvalidParameterValue"` / `ServiceExceptionReport` → código `5`.
  - `expect_image`: valida `Content-Type` (`image/*`), magic bytes (`PNG`/`JPEG`/`TIFF`), formato solicitado vs recibido (`SCHEMA_CHANGED`), rechaza XML embebido en HTTP 200 (`<ServiceExceptionReport>`) → código `5`, y aplica una heurística de umbral relativo al tamaño (`286 + 0.01*W*H` para `W*H >= 16`) para detectar teselas históricas en blanco habituales → `NO_DATA` (código `3`) sin escribir fichero.
  - `expect_xml`: valida XML bien formado y rechaza `ExceptionReport` → código `5`.
  - Reintentos en `429/502/503/504`, `TimeoutException`, `ConnectError` y `RemoteProtocolError` (`RemoteDisconnected`), respetando `Retry-After`.
- **Límites de memoria y descarga:**
  - Límite de respuesta en memoria: `5 MB` para JSON/XML y `20 MB` para binarios (configurable).
  - `--out` escribe en streaming a fichero temporal en el mismo directorio y renombra atómicamente (`os.replace`) tras validar cabecera y tamaño mínimo.
  - Cálculo previo de píxeles en `map`/`ortho`/`dem` antes de llamar a la red (`width/height <= 4096`); error `USAGE` (`2`) inmediato si excede.
  - `bounds` usa `skipGeometry=true` por defecto y paginación acotada.
- **Licencias y atribución (`attribution.py`, `LICENSE`, `NOTICE`):**
  - Código bajo licencia **MIT** (`LICENSE`).
  - `NOTICE` separa explícitamente código (MIT) de datos IGN/CNIG/IDEE (CC BY 4.0, Orden FOM/2807/2015) e incluye aviso de proyecto comunitario no oficial.
  - Toda respuesta con datos incluye `meta.attribution` con la fórmula literal de SCNE según producto (p. ej. `"PNOA 2023 CC-BY 4.0 scne.es"`, `"MDT25-cob2 2015-2021 CC-BY 4.0 scne.es"`, `"CC-BY 4.0 scne.es"`) y `meta.retrieved_at` ISO-8601.
- **Estructura del paquete:**
  ```
  src/ign_cli/
    __init__.py, cli.py, config.py, errors.py, http.py, cache.py, output.py, attribution.py, models.py
    geo/{__init__.py, bbox.py, wkt.py, crs.py}
    adapters/{__init__.py, processes.py, features.py, maps.py, wcs.py, sismologia.py}
    commands/{__init__.py, elevation.py, profile.py, bounds.py, ortho.py, map.py, transform.py, search.py, dem.py, quakes.py}
  tests/
    conftest.py, test_smoke.py, fixtures/, adapters/, live/
  ```

---

## 5. Plan de tareas ordenadas

- **Fase 0 — Auditoría y esqueleto local (esta sesión):**
  1. Auditoría crítica independiente y re-verificación de sondas clave.
  2. Creación de `PLAN.md`, `LICENSE`, `NOTICE`, `pyproject.toml`.
  3. Inicialización del esqueleto `src/ign_cli/` y `tests/` + verificación local (`pytest`, `ign --version`, `git status` limpio respecto a archivos de investigación).
- **Fase 1 — Infraestructura común (`core`):**
  1. `config.py` (variables `IGN_CLI_*`, timeouts, límites de bytes, XDG cache dir).
  2. `http.py` (sesión `httpx`, reintentos incl. `RemoteProtocolError`, validadores semánticos, streaming cap).
  3. `cache.py` (caché XDG atómica con TTL y reloj inyectable).
  4. `output.py`, `attribution.py`, `geo/{bbox,wkt,crs}.py`, opciones globales en `cli.py` (`--format`, `--out`, `--dry-run`, `--no-cache`, `--provenance`, `--timeout`, `--retries`, `-q/-v`).
  5. Tests unitarios del núcleo.
- **Fase 2 — Core 5 (Parte A: `elevation`, `profile`, `bounds`):**
  1. `adapters/processes.py` + `commands/elevation.py` + `commands/profile.py`.
  2. `adapters/features.py` + `commands/bounds.py` (`skipGeometry=true` por defecto, `--geometry`).
  3. Fixtures reales recortados + tests de adaptador y `CliRunner`.
- **Fase 3 — Core 5 (Parte B: `map`, `ortho`):**
  1. `adapters/maps.py` (WMS 1.3 con inversión `lat,lon`, validación 4096 px, detección XML en 200 y tesela vacía 379 B, `--list-years`).
  2. `commands/map.py` + `commands/ortho.py` + escritura atómica `--out`.
  3. Fixtures reales + tests de adaptador y `CliRunner`.
- **Fase 4 — Extensión MVP (`transform`, `search`, `dem`, `quakes`):**
  1. `commands/transform.py` (reutilizando `processes.py`).
  2. `commands/search.py` (reutilizando `features.py` sobre `namedplace` con `etiqueta=`).
  3. `adapters/wcs.py` + `commands/dem.py` (WCS 2.0.1 MDT/MDS, cálculo previo 4096 px, auto-transformación 4326→25830).
  4. `adapters/sismologia.py` + `commands/quakes.py` (GeoRSS + filtros cliente).
  5. Fixtures reales + tests de adaptador y `CliRunner`.
- **Fase 5 — Integración live y endurecimiento:**
  1. `tests/live/` con `@pytest.mark.live` (1 test por comando, tope `IGN_CLI_LIVE_LIMIT=15`).
  2. Revisión integral de códigos de salida, `meta.attribution`, mensajes de error y `--dry-run`.
- **Fase 6 — Documentación de usuario y CI:**
  1. `CHANGELOG.md`, `AGENTS.md`, `.github/workflows/ci.yml` (`ruff`, `mypy`, `pytest` sin red, `build`).
  2. Actualización del `README.md` de usuario (cuando se cierre la implementación de v0.1).

---

## 6. Estrategia de testing

1. **Tests unitarios puros (sin red):** validación de `bbox`, `wkt`, `crs`, `cache` (TTL con reloj inyectado), `output`, `attribution` y límites de tamaño.
2. **Tests de contrato de adaptadores (`respx` / `httpx.MockTransport`):** usando fixtures reales recortados y fechados (`<50 KB`) en `tests/fixtures/`, con al menos un test por cada trampa conocida:
   - HTTP 200 con `InvalidParameterValue` (`api-processes`),
   - `-9999` fuera de cobertura (`getElevation`),
   - `RemoteProtocolError` (`RemoteDisconnected`) con recuperación en reintento,
   - `skipGeometry=true` vs `--geometry` (`bounds`),
   - `q=` no usado en `namedplace` (`etiqueta=` obligatorio),
   - HTTP 200 con `<ServiceExceptionReport>` XML (WMS 5000 px),
   - Tesela JPEG vacía de 379 B en `ortho --year`,
   - HTTP 400 `<ExceptionReport>` en WCS (`MAXSIZE=4096`),
   - GeoRSS `sismologia.xml` y filtros `--min-mag` / `--limit`.
3. **Tests de CLI (`click.testing.CliRunner`):** envoltorio JSON válido en `stdout`, errores JSON en `stderr`, todos los códigos de salida (`0, 2, 3, 4, 5, 6, 7`), `--dry-run` sin red, `--out` sin volcar binario a `stdout` y presencia obligatoria de `meta.attribution`.
4. **Tests de integración live (`tests/live/`):** marcados `@pytest.mark.live`, desactivados por defecto; solo corren con `IGN_CLI_LIVE=1` y presupuesto máximo `IGN_CLI_LIVE_LIMIT=15`. Nunca se ejecutan en CI de PR.

---

## 7. Criterios de aceptación (Definition of Done v0.1)

1. `pip install -e .` en un entorno limpio instala únicamente `click` y `httpx` (y sus transitivas mínimas).
2. `ign --help`, `ign --version` y `ign <cmd> --help` funcionan con ejemplos claros de orden de coordenadas.
3. Los 9 comandos (`elevation`, `profile`, `bounds`, `ortho`, `map`, `transform`, `search`, `dem`, `quakes`) devuelven JSON estable en `stdout` con `{command, ok, results, meta}` y `meta.attribution` no vacío.
4. Todas las trampas semánticas documentadas (HTTP 200 con error, `-9999`, 379 B, 4096 px, `skipGeometry=true`, `RemoteDisconnected`) están cubiertas por tests offline.
5. `pytest -q` pasa sin red en `< 15 s`.
6. `IGN_CLI_LIVE=1 pytest -m live` pasa contra los servicios oficiales dentro del presupuesto de peticiones.
7. `ruff check src tests` y `mypy src` pasan sin errores.
8. Cero secretos, cero LLMs internos, cero automatización de CAPTCHA del CNIG, cero dependencias geoespaciales pesadas.
