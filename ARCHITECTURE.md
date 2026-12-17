# ARCHITECTURE — `ign-cli`

## 1. Decisión de lenguaje

**Python ≥3.11**, CLI con **`click`** + **`httpx`** + stdlib. Es la recomendación y estas son las razones:

- **Encaja con Reforma Digital**: las CLIs de `clis/` son 4 Python y 2 Go; las referencias más maduras
  (`renfe-cli`, `alsa-cli`) son Python/Typer. `renfe-cli` es además el precedente exacto de
  «CLI Python → port a TypeScript en `packages/`», que es lo que necesitaría la web de Reforma Digital.
- **Es ligera**: núcleo ≈ 0,7 MB / 8 paquetes. En este mismo entorno, geopandas son 71,8 MB y rasterio
  53,5 MB; gdal y pdal directamente no se instalan. En Go el binario sería igual de ligero, pero el
  ecosistema de tests con HTTP simulado (responses/respx) y de publicación (PyPI Trusted Publishing,
  `uvx`) está más maduro y los mantenedores de Reforma Digital revisan más rápido lo que ya conocen.
- **Distribución**: `uvx ign-cli`, `pipx install ign-cli`, `uv tool install ign-cli` y `pip`. PyPI estaba
  libre (`ign-cli`, 2026-12-17). Un binario Go añadiría GoReleaser, attestations y un segundo toolchain
  sin beneficio de rendimiento (el cuello de botella es la red: 30 ms-2,5 s por petición).
- **Alternativas descartadas**: Node/TypeScript (obligaría a un runtime por usuario; se reserva para
  un eventual port en `packages/`), Typer (12 paquetes y 4,5 MB por pydantic+rich para lo que click
  hace con 0,1 MB), argparse (0 deps pero sin subcomandos cómodos ni `CliRunner`).

## 2. Estructura del repositorio

```
ign-cli/
├── pyproject.toml            # PEP 621; [project.optional-dependencies] geo, lidar, mcp, dev
├── README.md
├── LICENSE                   # MIT
├── CHANGELOG.md
├── AGENTS.md                 # convenciones para agentes (tipo Reforma Digital)
├── src/ign_cli/
│   ├── __init__.py           # __version__
│   ├── cli.py                # click group + registro de comandos; configura --format, --crs, etc.
│   ├── config.py             # timeout, reintentos, UA, caché; env vars
│   ├── http.py               # cliente httpx: sesión, timeout, reintentos, backoff, validación de cuerpo
│   ├── cache.py              # XDG, sha256 de clave, TTL por tipo
│   ├── errors.py             # IgnCliError y subclases -> código de salida + JSON de error
│   ├── output.py             # envoltorio {command, ok, results, meta}; pretty; ndjson
│   ├── geo/
│   │   ├── wkt.py            # POINT/MULTIPOINT/LINESTRING, coma+espacio (regla del servicio)
│   │   ├── bbox.py           # parseo/validación minlon,minlat,maxlon,maxlat
│   │   └── crs.py            # identificación y ordenación de ejes por CRS (WMS 1.3 vs CRS84)
│   ├── adapters/
│   │   ├── processes.py      # api-processes.idee.es (getElevation, elevationProfile, transform…)
│   │   ├── features.py       # api-features.ign.es y .idee.es (items, paginación, queryables)
│   │   ├── maps.py           # WMS/WMTS/API-Maps (map, ortho, ortos históricas)
│   │   ├── wcs.py            # MDT/MDS GetCoverage (subset x/y, MAXSIZE 4096)
│   │   ├── cartociudad.py    # geocode find/candidates/reverseGeocode
│   │   ├── sismologia.py     # GeoRSS
│   │   ├── landcover.py      # WFS/API-Features CORINE (v0.2)
│   │   ├── cdd.py            # Centro de Descargas: listados HTML (v0.2, solo listar)
│   │   └── catalogo.py       # ATOM, CSW, datasets (v0.2)
│   ├── models.py             # dataclasses con to_dict(); sin pydantic
│   ├── commands/             # un módulo por comando: elevation.py, profile.py, transform.py,
│   │   │                     # bounds.py, toponym.py, geocode.py, map.py, ortho.py, quakes.py,
│   │   │                     # dem.py, stats.py
│   │   └── _validate.py
│   ├── attribution.py        # textos literales CC BY 4.0 por producto (LICENCIAS.md §2.2)
│   └── mcp/                  # (v1.0) server.py, tools.py; extra [mcp]
├── tests/
│   ├── fixtures/             # respuestas reales grabadas y recortadas (JSON, XML, PNG cabecera)
│   ├── test_cli_*.py         # CliRunner, sin red
│   ├── adapters/             # respx/httpx.MockTransport
│   └── live/                 # @pytest.mark.live, solo con IGN_CLI_LIVE=1
├── docs/
│   ├── API.md                # endpoints, límites y rarezas verificadas
│   └── CONTRIBUTING.md
└── .github/workflows/ci.yml  # lint, typecheck, tests (sin red), build, publicación
```

Sin carpeta `scripts` ni notebooks. Todo lo que se usa para investigar vive en `tools/` solo si es
necesario (ninguno en v0.1).

## 3. Capa HTTP (`http.py`)

- Un `httpx.Client` por proceso, con `timeout=Timeout(config.timeout, connect=10)`, `follow_redirects=True`
  (el CNIG devuelve 301/302), `headers={"User-Agent": UA, "Accept": ...}`.
- Reintentos **solo** en 429/502/503/504 y excepciones de red/timeout; backoff 1s, 2s, 4s; respetar
  `Retry-After`. Nunca en 200 con error lógico, 400/403/404.
- **Validación de cuerpo**: función `expect_json` / `expect_image` / `expect_xml_gml`. Si el
  Content-Type no es el esperado o el cuerpo es un `ServiceExceptionReport` / `InvalidParameterValue`
  → `UpstreamError` (código 5), no se intenta parsear.
- Puntos con rareza documentada: WMS puede devolver XML de error con HTTP 200; las ortofotos
  históricas vacías pesan ~379 B; WCS devuelve `ExceptionReport` con HTTP 400; API-Coverages da 500
  (no se usa); api-processes responde de forma síncrona y devuelve `InvalidParameterValue` con HTTP 200.
- Un solo lugar construye URLs (los adaptadores) y ninguno concatena parámetros a mano: siempre
  `params=` para que el orden y el encoding sean estables (clave de caché reproducible).

## 4. Modelos de datos (`models.py`)

Dataclasses inmutables con `to_dict()` y `crs` explícito. Nada de pydantic. Ejemplos:

```python
@dataclass(frozen=True)
class Point:
    lat: float; lon: float; crs: str = "EPSG:4326"

@dataclass(frozen=True)
class ElevationResult:
    lat: float; lon: float; elevation_m: float | None; status: Literal["ok", "out_of_coverage"]

@dataclass(frozen=True)
class Place:
    label: str; kind: str | None; lat: float | None; lon: float | None; ngbe_code: str | None

@dataclass(frozen=True)
class Event:
    time: datetime; magnitude: float; place: str; lat: float; lon: float; url: str
```

Los modelos no conocen HTTP. La conversión JSON→modelo vive en cada adaptador.

## 5. Adaptadores por servicio

| Adaptador | Servicio | Particularidades que encapsula |
|---|---|---|
| `processes.py` | `api-processes.idee.es` | WKT obligatorio; `MULTIPOINT` con coma+espacio; `coordinatesTransform` solo `[x,y]` y un punto; `-9999`; `LINESTRING` prohibido en perfil |
| `features.py` | `api-features.ign.es` / `.idee.es` | Filtros por propiedad (`nameunit`, `etiqueta`), no `q`; `limit` moderado y `offset` de `next`; geometrías enormes; `--no-geometry` recortando en cliente |
| `maps.py` | WMS/WMTS IGN, API-Maps | BBOX lat,lon en WMS 1.3 (EPSG:4326) vs lon,lat en CRS84; máx 4096 px; XML de error con 200; tesela vacía de 379 B; capas históricas `PNOA{year}` |
| `wcs.py` | `servicios.idee.es/wcs-inspire/mdt`, `wcs-mds.idee.es/mds` | Ejes `x`/`y` en metros; `subset=x(min,max)`; formato `image/tiff`; máx 4096 px de salida; error 400 XML |
| `cartociudad.py` | `www.cartociudad.es` | `find` da coords; `candidates` puede dar lat=0/lng=0 en poblaciones; `reverseGeocode` |
| `sismologia.py` | `www.ign.es/.../sismologia.xml` | GeoRSS con `geo:lat`/`geo:long`, descripción en texto, ventana fija de 10 días |
| `cdd.py` (v0.2) | `centrodedescargas.cnig.es` | POST de formulario `archivosSerie`; ~20 filas/página; HTML frágil; **solo listar**; la descarga exige reCAPTCHA → error `BLOCKED` |
| `landcover.py` (v0.2) | WFS/API-Features `ocupacion-suelo` | CORINE es lo que sirven estos; SIOSE solo empaquetado |

Regla: **cada adaptador solo hace peticiones y devuelve modelos**; la decisión de comando, formato y
código de salida está en `commands/`. Un cambio de endpoint se toca en un solo fichero y en su fixture.

## 6. Caché y ficheros descargados

- Caché en `~/.cache/ign-cli` (XDG) con `index.json` (o una entrada por fichero con sufijo `.meta.json`).
  Clave `sha256(método + url + sorted(params))`. TTL por adaptador (ver `CLI_SPEC.md` §6). No cachea
  errores. Escritura atómica (temporal + `os.replace`).
- **Descargas grandes** (`--out`): no tocan la caché de respuestas; se escriben a un temporal en el
  mismo directorio y se renombran al validar el `Content-Type`/tamaño mínimo. `--out` nunca se
  refresca sin `--force`.
- Estimación de tamaño: WMS/WCS calculan `width*height*bytes_por_pixel` antes de pedir y avisan si
  supera 4096 px o si el bbox excede lo razonable; `--dry-run` saca esa estimación y la URL.
- Nada de ficheros en el repo ni en `/tmp` con datos del usuario: solo caché del usuario.

## 7. Configuración

- `config.toml` opcional en `$XDG_CONFIG_HOME/ign-cli/config.toml` (timeout, reintentos, formata por
  defecto, host base si se necesita un espejo). Variables de entorno pisan el fichero; los flags pisan
  todo. No hay secretos.
- Sin `settings` global mutable: `Config` dataclass congelada que se pasa por contexto de click.

## 8. Separación ligero / pesado

- **Núcleo (obligatorio, 8 paquetes, 0,7 MB)**: `click`, `httpx`, stdlib (`json`, `xml.etree`, `csv`,
  `hashlib`, `zipfile`, `datetime`, `dataclasses`). Con esto funcionan TODOS los comandos del MVP,
  incluidos `map`/`ortho` (se guardan bytes) y `dem` (se guarda el GeoTIFF).
- **Extras**: `[geo]` pyproj (10,2 MB) + shapely (17,5 MB) para `--bulk`, recorte por polígono,
  reproyección local; `[lidar]` laspy[lazrs] (15,4 MB) para `lidar inspect`/`clip` (v0.2+, post-descarga
  manual); `[mcp]` (v1.0) SDK oficial; `[dev]` pytest, respx, ruff, mypy.
- **Lo que no entra**: geopandas, rasterio, gdal, pdal en ninguna versión como dependencia Python.
  Se documentan como herramientas externas recomendadas para análisis posterior. `owslib` no entra
  en el núcleo: los XML que usamos (GetCapabilities de WMS, GeoRSS) se leen con `xml.etree`; si en
  v0.2 crece la variedad OGC, puede ser extra.
- Si en v1.0 alguien quiere `dem --clip` con rasterio, será un extra `[raster]`, nunca dependencia
  base. Esto se decide con la regla: *el 90% de las consultas son de una petición y no necesitan abrir
  el ráster*.

## 9. Pruebas

- **Unitarias de adaptadores** con `respx`/`httpx.MockTransport` sobre fixtures reales grabados el
  2026-12-17 (recortados a <50 KB): una por rareza (WKT vs GeoJSON, `-9999`, coma+espacio, 4096 px,
  tesela vacía 379 B, XML de error con 200, `[x,y]` vs pares, `next`/offset, GeoRSS, etc.).
- **De CLI** con `click.testing.CliRunner`: salida JSON, códigos de salida, errores por stderr,
  `--out` no escribe en stdout, `--dry-run`, caché (hit/miss con reloj fijo), `--pretty`.
- **De integración real** `tests/live/` marcadas `live`, se ejecutan solo con `IGN_CLI_LIVE=1` y un
  `IGN_CLI_LIVE_LIMIT` de peticiones (por defecto 20) para no abusar de los servicios; CI no las corre.
- **Contrato**: los fixtures están fechados; un test avisa de su antigüedad (warn si >180 días) y el
  job semanal `live-smoke` (cron, no en PR) marque drift sin bloquear.
- Cobertura objetivo ≥85% en adaptadores y comandos; no se exige en `cli.py` (bootstrap).

## 10. CI, distribución y versionado

- **GitHub Actions**: `lint` (ruff), `type` (mypy), `test` (3.11, 3.12, 3.13 en Linux; 3.12 en macOS),
  `build` (`uv build`), `live-smoke` (cron semanal, con `IGN_CLI_LIVE=1`).
- **Publicación**: `release` por tag `vX.Y.Z` → PyPI con Trusted Publishing (OIDC, sin token). Opcional
  en v0.2: Homebrew/Scoop y `docker` para `linux/arm64` (tiene sentido porque el dato LiDAR se procesa
  en máquinas grandes y aquí hubo que usar ARM).
- **Versionado**: SemVer. Antes de 1.0, cambios de esquema de salida se anuncian en CHANGELOG y se
  permiten con aviso `meta.deprecation`. `ign --version` imprime versión + fecha de los contratos.
- **Sin servidores, sin secretos, sin costes**: PyPI, GitHub Actions (gratis en repos públicos) y npm
  si se publica el cliente (no necesario). Los mantenedores de Reforma Digital pueden pinchar el
  submódulo y Dependabot lo revisará semanalmente (convención que ya usan).

## 11. MCP

- v1.0: `ign mcp` por stdio usando el SDK oficial `mcp` (extra `[mcp]`), `McpServer` con una
  herramienta por comando de lectura, descripciones cortas en castellano, `readOnlyHint: true`,
  salida JSON idéntica a la CLI. `ign mcp --list-tools` para depurar. No expone escritura ni descargas
  bloqueadas (no hay).
- Para Reforma Digital, si piden servidor en la web: **port TypeScript** en `packages/ign` del mismo
  núcleo (la capa de servicios), como se hizo con `renfe-cli` → `packages/renfe`; el MCP de la web es
  un envoltorio sobre esa capa. La CLI Python y el port TS comparten fixtures/contrato, no código.
- Coste esperado del port: ~2-3 días; se hace solo si se acuerda con los mantenedores.

## 12. Riesgos de arquitectura y mitigación

| Riesgo | Mitigación |
|---|---|
| Endpoints internos del Centro de Descargas (HTML) cambian | Adaptador aislado, fixture fechado, solo comandos de listado en v0.2; nunca en el camino crítico del MVP |
| `api-processes` cambia reglas de entrada (WKT, MULTIPOINT) | Tests de contrato + fixture + mensaje de error con `hint` |
| Cambios de esquema JSON de `api-features` | Validación de campos mínimos y error `SCHEMA_CHANGED` (7); fixtures fechados |
| Límites de tamaño (4096 px) sorprenden al agente | Cálculo previo y error con sugerencia (`lower res` / `split bbox`) |
| Bloqueos por IP (403/429) | UA identificable, backoff, `Retry-After`, sin paralelismo por defecto; error `BLOCKED` claro |
| Licencias | `attribution.py` con literales de SCNE; test que comprueba que toda respuesta de datos la incluye |
| Deriva del proyecto | CHANGELOG, `live-smoke` semanal, fecha visible en `--provenance` |
