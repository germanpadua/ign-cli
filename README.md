# ign-cli

[Plan de producto y progreso](docs/PLAN.md)

**La geografía pública de España, desde tu terminal y tus agentes de IA.**

Consulta mapas oficiales, fotografías aéreas históricas, elevaciones, límites administrativos y terremotos recientes. Sin registro, sin claves y con atribución integrada.

[![CI](https://github.com/germanpadua/ign-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/germanpadua/ign-cli/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/ign-cli.svg)](https://pypi.org/project/ign-cli/)
[![PyPI Downloads](https://img.shields.io/pypi/dm/ign-cli.svg)](https://pypi.org/project/ign-cli/)
[![Release](https://img.shields.io/github/v/release/germanpadua/ign-cli)](https://github.com/germanpadua/ign-cli/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

> **Los datos ya son públicos. Acceder a ellos debería ser sencillo.**

CLI *agent-first* en Python para consultar los **servicios geoespaciales oficiales de España (IGN, CNIG e IDEE)** desde terminal, scripts o agentes de IA:

| ¿Qué quieres saber? | Comando |
| --- | --- |
| ¿Cómo era mi ciudad en 1956? | `ign ortho` |
| ¿A qué altitud está este lugar? | `ign elevation` |
| ¿Qué desnivel tiene esta ruta? | `ign profile` |
| ¿Dónde termina mi municipio? | `ign bounds` |
| ¿Dónde ha habido terremotos recientemente? | `ign quakes` |
| ¿Cómo puedo obtener el terreno para un modelo 3D? | `ign dem` |

- **Sin cuentas ni claves:** acceso anónimo, 100 % de solo lectura y sin infraestructura propia ni LLMs internos.
- **Núcleo:** únicamente `click>=8.1`, `httpx>=0.27` y la biblioteca estándar de Python (sin GDAL, `rasterio`, `geopandas` ni `Pillow`).
- **Diseñada para agentes y automatización:** salida JSON/NDJSON estable en `stdout`, errores siempre en JSON en `stderr`, códigos de salida deterministas (`0–7`, `130`), `--dry-run` y validación estructural de imágenes y geometrías.
- **Atribución integrada.** Consulta `meta.attribution` antes de reutilizar datos. Las condiciones autonómicas y municipales varían por servicio.

> **Proyecto comunitario no oficial:** `ign-cli` no está afiliado, patrocinado ni avalado por el Instituto Geográfico Nacional (IGN), el Centro Nacional de Información Geográfica (CNIG) ni el Sistema Cartográfico Nacional (SCNE). No automatiza descargas protegidas por reCAPTCHA (p. ej. teselas LiDAR LAZ del Centro de Descargas).

---

## Ejemplos visuales generados con `ign-cli`

### Comparativa histórica de Madrid: Vuelo Americano (1956–1957) vs. PNOA (2020)

| Vuelo Americano 1956–1957 (`AMS_1956-1957`) | PNOA 2020 (`PNOA2020`) |
| :---: | :---: |
| ![Ortofoto histórica de Madrid 1956-1957](https://raw.githubusercontent.com/germanpadua/ign-cli/main/docs/assets/ortho-madrid-1956.jpg) | ![Ortofoto PNOA 2020 de Madrid](https://raw.githubusercontent.com/germanpadua/ign-cli/main/docs/assets/ortho-madrid-2020.jpg) |
| *`AMS_1956-1957 CC-BY 4.0 scne.es`* | *`PNOA 2020 CC-BY 4.0 scne.es`* |

```bash
ign ortho --bbox -3.705,40.408,-3.675,40.428 --year AMS_1956-1957 --size 600x400 --out ortho-madrid-1956.jpg
ign ortho --bbox -3.705,40.408,-3.675,40.428 --year 2020          --size 600x400 --out ortho-madrid-2020.jpg
```

### Mapa base IGN (`ign map`)

![Mapa base IGN de Madrid centro y Retiro](https://raw.githubusercontent.com/germanpadua/ign-cli/main/docs/assets/map-madrid.png)

*Mapa base generado con `ign map` · Datos: `CC-BY 4.0 scne.es`*

```bash
ign map --bbox -3.705,40.408,-3.675,40.428 --layer ign-base --size 600x400 --out map-madrid.png
```

### Perfil topográfico de Sierra Nevada (`ign profile`)

![Perfil de elevación en Sierra Nevada](https://raw.githubusercontent.com/germanpadua/ign-cli/main/docs/assets/profile-sierra-nevada.svg)

```bash
ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100
```

---

## Instalación

Requiere **Python `>= 3.11`** (Linux y macOS).

```bash
# Instalación recomendada desde PyPI
uv tool install ign-cli

# Alternativas con pipx o pip
pipx install ign-cli
pip install ign-cli
```

Comprueba la instalación:

```bash
ign --version
# ign 0.2.0 (contracts verified 2026-12-26)
```

Para desarrollo local:

```bash
git clone https://github.com/germanpadua/ign-cli.git
cd ign-cli
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

---

## Comandos disponibles

Los extras opcionales `images` (comparativas `ortho --compare`) y `mcp` (servidor `ign mcp`) se instalan con `pip install "ign-cli[images,mcp]"` o `uv tool install "ign-cli[images,mcp]"` (en desarrollo local, `.venv/bin/pip install -e ".[dev,images,mcp]"`).

| Comando | Servicio oficial | Qué hace | Ejemplo rápido |
| --- | --- | --- | --- |
| `elevation` | `api-processes.idee.es` | Altitud puntual, lotes GeoJSON (`--points`) o estadísticas (`--bbox --stats`) | `ign elevation --lat 36.84 --lon -2.46` |
| `profile` | `api-processes.idee.es` | Perfil GPX, GeoJSON o entre dos puntos (`LAT,LON`) con desnivel acumulado | `ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100` |
| `bounds` | `api-features.ign.es` | Límites administrativos (`skipGeometry=true` por defecto; `--out` implica `--geometry`) | `ign bounds --name "Almería" --level municipio` |
| `map` | `www.ign.es` (WMS 1.3.0) | Mapa base (`ign-base`) u ortofoto actual (`pnoa`) en PNG/JPEG | `ign map --bbox -2.50,36.80,-2.42,36.88 --size 512x512 --out mapa.png` |
| `ortho` | WMS 1.3.0 | PNOA y catálogos autonómicos y municipales | `ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid.jpg` |
| `transform` | `api-processes.idee.es` | Transformación de coordenadas entre CRS (usa `--` con negativos) | `ign transform --from 4326 --to 25830 -- -2.46 36.84` |
| `search` | `api-features.ign.es` | Topónimos oficiales del Nomenclátor NGBE (`etiqueta=` exacto o `--bbox`) | `ign search "Sierra Nevada" --limit 5` |
| `dem` | `servicios.idee.es` (WCS 2.0.1) | Recorte MDT/MDS en GeoTIFF o PNG (auto-transforma 4 esquinas desde `4326`) | `ign dem --bbox 439800,4474600,440000,4474800 --crs EPSG:25830 --res 25 --out mdt.tif` |
| `quakes` | `www.ign.es` (GeoRSS) | Terremotos recientes en España (últimos 10 días) con filtros locales | `ign quakes --min-mag 3.0 --limit 5` |
| `geocode` | CartoCiudad | Dirección a coordenadas | `ign geocode "Puerta del Sol, Madrid"` |
| `reverse` | CartoCiudad | Dirección próxima | `ign reverse --lat 40.4168 --lon -3.7038` |
| `landcover` | IDEE | SIOSE AR / CODIIGE: cubiertas del suelo por punto o zona | `ign landcover --lat 40.4130 --lon -3.6830` |
| `providers` | Catálogos WMS | Inspeccionar y actualizar metadatos de ortofotos | `ign providers check madrid` |
| `parcel` | Catastro INSPIRE | Parcela por referencia o punto | `ign parcel --lat 40.416004 --lon -3.703881` |
| `buildings` | Catastro INSPIRE | Huellas por parcela, zona, lugar o centro | `ign buildings --place "Puerta del Sol, Madrid" --radius 60 --out edificios.geojson` |
| `timeline` | CartoCiudad y WMS | Buscar ortofotos por zona y fecha | `ign timeline --place "Alcalá de Henares, Madrid" --from 1940` |
| `atlas` | CartoCiudad y WMS | Comparar vuelos en un HTML autónomo | `ign atlas --place "Alcalá de Henares, Madrid" --limit 4 --out atlas.html` |
| `terrain` | IDEE | Superficie 3D | `ign terrain --bbox -3.72,40.40,-3.71,40.41 --out terreno.obj` |
| `describe` | Local | Esquemas de entrada | `ign describe elevation` |
| `mcp` | Local | Servidor MCP por stdio | `ign mcp` |

El [catálogo de ortofotos](docs/USAGE.md#catálogo-de-ortofotos) incluye fuentes de las 17 comunidades autónomas, el PNOA y el Ayuntamiento de Madrid. Hay vuelos limitados a una ciudad o una zona concreta. Consulta la cobertura con `--coverage --bbox` y la atribución antes de reutilizar las imágenes.

En la [guía del atlas](docs/USAGE.md#buscar-vuelos-y-crear-un-atlas) puedes consultar el coste antes de descargar imágenes, elegir los proveedores y abrir el resultado sin conexión.

Para consultar todas las capas elegibles sin el límite predeterminado de cuatro imágenes, utiliza el [modo completo](docs/USAGE.md#atlas-de-todos-los-años). Puede generar archivos grandes.

```bash
ign atlas --place "Alcalá de Henares, Madrid" --radius 3000 --all-years --out alcala-completo.html
```

La [guía del Catastro](docs/USAGE.md#parcelas-y-edificios) explica los campos, los límites del WFS estatal y la cobertura foral. Para consultar las capas actuales y revisar cambios, usa la [gestión de proveedores](docs/USAGE.md#gestión-de-proveedores).

### Madrid en 1927 y 2025

![Centro de Madrid en 1927 a la izquierda y 2025 a la derecha](https://raw.githubusercontent.com/germanpadua/ign-cli/main/docs/assets/madrid-1927-2025.jpg)

Fuente del montaje [Geoportal del Ayuntamiento de Madrid](https://geoportal.madrid.es/IDEAM_WBGEOPORTAL/dataset.iam?id=SPA_28079_SERVICIO_ORTOFOTO_1927_08_VC). Las dos imágenes cubren el mismo rectángulo.

```bash
ign ortho --list-providers
ign ortho --provider madrid-ciudad --list-years
ign ortho --provider madrid-ciudad --compare ORTO_1927_E10000_08_10 ORTO_2025_10_20 \
  --bbox -3.72,40.40,-3.68,40.43 --size 480x480 --out madrid.jpg
```

> Consulta la guía detallada de opciones y ejemplos por comando en [`docs/USAGE.md`](docs/USAGE.md).

---

## Recetas prácticas

### 1. Altitud de un punto y salida JSON estándar

```bash
ign elevation --lat 36.84 --lon -2.46
```

```json
{
  "command": "elevation",
  "ok": true,
  "results": [
    {
      "lat": 36.84,
      "lon": -2.46,
      "elevation_m": 17.26,
      "status": "ok"
    }
  ],
  "meta": {
    "source": "api-processes.idee.es",
    "attribution": "CC-BY 4.0 scne.es",
    "retrieved_at": "2026-12-17T20:09:38Z",
    "cached": false,
    "elapsed_ms": 1912,
    "crs": "EPSG:4326"
  }
}
```

### 2. Exportar el límite municipal a GeoJSON y consultar código INE/NUTS

```bash
# Metadatos ligeros (sin geometría, ~2 KB)
ign bounds --name "Almería" --level municipio

# Con geometría validada (anillos cerrados) guardada atómicamente en disco
ign bounds --name "Almería" --level municipio --out almeria.geojson
```

### 3. Terremotos recientes en formato NDJSON con `jq`

```bash
ign quakes --min-mag 2.5 --last 7d --format ndjson | jq -r '[.time, .magnitude, .place] | @tsv'
```

### 4. Inspeccionar la petición sin tocar la red (`--dry-run`)

```bash
ign dem --bbox -3.72,40.40,-3.71,40.41 --res 25 --out mdt.tif --dry-run
```

---

## Contrato *agent-first* (`stdout`, `stderr` y códigos de salida)

- **Opciones globales** (aceptadas **antes o después** de cualquier subcomando; en `transform`, siempre antes de `--`):
  `--format json|pretty|ndjson`, `--timeout SEG`, `--retries N`, `--no-cache`, `--cache-dir DIR`, `--crs EPSG:4326|EPSG:25830|CRS84`, `--provenance`, `--dry-run`, `-q/--quiet`, `-v/--verbose`, `--help` (`--version` en la raíz `ign --version`).
- **`stdout` (`--format json|pretty`):** siempre un único documento JSON `{command, ok, results, meta}`.
- **`stdout` (`--format ndjson`):** una línea JSON por elemento de `results`, inyectando `"attribution"` en cada línea para preservar la atribución de cada fuente en *streaming*.
- **`stderr`:** siempre un único objeto JSON `{"error": {"code", "message", ...}}` en caso de fallo (incluyendo `"diagnostics"` si se usa `--verbose` sin `--quiet`, incluso ante interrupción `Ctrl+C`). En operaciones exitosas con `--verbose` (y sin `--quiet`), `stderr` emite `{"diagnostics": [...]}` sin alterar `stdout`.

```json
{
  "error": {
    "code": "NO_DATA",
    "message": "La ortofoto devuelta es uniforme y no contiene cobertura útil (tesela vacía).",
    "detail": "285 bytes (8x8, image/jpeg)"
  }
}
```

| Código | Significado | Errores habituales |
| --- | --- | --- |
| `0` | Éxito | Respuesta válida con datos o `--dry-run` |
| `1` | Error interno inesperado | Excepción no controlada (siempre serializada en JSON) |
| `2` | Error de uso / argumentos | Opciones inválidas, CRS incompatible, `--out` existente sin `--force`, `--last > 10d` |
| `3` | Sin datos / fuera de cobertura | Punto `-9999`, búsqueda vacía, tesela vacía en `ortho` |
| `4` | Error de red o timeout | DNS, conexión rechazada, corte de socket, timeout |
| `5` | Error del servicio remoto | HTTP 5xx, `InvalidParameterValue`, `<ServiceExceptionReport>`, redirección no permitida |
| `6` | Bloqueo o límite de tasa | HTTP 403 / 429 tras reintentos |
| `7` | Esquema o binario inválido | HTML/XML inesperado, PNG/JPEG/TIFF truncado o corrupto, anillo GeoJSON abierto |
| `130` | Interrumpido (`SIGINT`) | Cancelación del usuario (`error.code = "INTERRUPTED"`) |

---

## Coordenadas, CRS, caché y uso responsable

- **Orden de coordenadas:**
  - `--bbox`: siempre `MIN_LON,MIN_LAT,MAX_LON,MAX_LAT` (o `MIN_X,MIN_Y,MAX_X,MAX_Y` en CRS proyectado). La inversión de ejes `lat,lon` de WMS 1.3.0 para `EPSG:4326` se aplica automáticamente.
  - `profile --from / --to`: `LAT,LON` en grados (`EPSG:4326`).
  - `transform`: pares `X Y` (`LON LAT` en `EPSG:4326`; usa `--` antes de valores negativos, p. ej. `ign transform --from 4326 --to 25830 -- -2.46 36.84`).
- **Escritura atómica (`--out`):** las salidas binarias/GeoJSON se escriben mediante fichero temporal + reemplazo atómico solo tras superar todas las validaciones estructurales. Si el destino existe, exige `--force`; si la descarga falla, el fichero previo queda intacto.
- **Caché local:** por defecto en `$XDG_CACHE_HOME/ign-cli` (o `~/.cache/ign-cli`), con TTL por servicio y preservación de `meta.retrieved_at` original. Desactívala con `--no-cache` o `IGN_CLI_NO_CACHE=1`.
- **Privacidad y cortesía:** las consultas van directamente al servicio oficial seleccionado sin telemetría ni intermediarios, con peticiones secuenciales, pausa de cortesía (`0.5 s`) entre lotes/páginas, timeout de `30 s` y máximo `2` reintentos respetando `Retry-After`.

---

## Límites conocidos y hoja de ruta

- **Integridad de imágenes y detección de teselas vacías (`map`, `ortho`, `dem`):** valida el flujo comprimido `IDAT` completo en PNG (incluyendo filtros de scanline y fin de flujo `zlib`), la estructura `DHT`/`SOS`/`EOI` y **todos** los bloques MCU en **JPEG baseline (`SOF0`, 8 bits)**, así como la detección de teselas vacías en **JPEG baseline (`SOF0`)** y **PNG no entrelazado de 8 bits** (`color_type` 0, 2, 3 con `tRNS`, 4 y 6). No aplica la decodificación MCU completa ni detección de vacío a JPEG progresivo/aritmético (`SOF1`/`SOF2`), PNG entrelazado (`Adam7`) ni profundidad distinta de 8 bits; a tamaño `1×1` px opaco no se puede distinguir un píxel blanco válido de uno sin cobertura (un `1×1` transparente con alfa `0` sí se marca como vacío); teselas vacías con ruido o marcas de agua no uniformes tampoco se marcan como vacías.
- **WMS / WCS:** límite oficial de `4096×4096 px`.
- **Nomenclátor (`search`):** `api-features.ign.es` realiza coincidencia exacta sobre `etiqueta=` (usa `--bbox` para búsquedas espaciales).
- **Sismología (`quakes`):** ventana oficial de los últimos 10 días (`--last 1d..10d`) con timestamps en UTC.
- **LiDAR / Centro de Descargas CNIG:** fuera de alcance (protegido por reCAPTCHA v3).
- **MCP** requiere el extra `mcp`. El servidor stdio ofrece consultas de solo lectura y excluye parámetros de fichero.

---

## Desarrollo, pruebas y documentación

```bash
# Suite offline (sin red), linter y tipado estricto
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/mypy src

# Tests de integración contra los servicios oficiales (opt-in)
IGN_CLI_LIVE=1 .venv/bin/pytest -m live -q
```

- **Documentación:** [`docs/USAGE.md`](docs/USAGE.md) · [`CHANGELOG.md`](CHANGELOG.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`SECURITY.md`](SECURITY.md) · [`AGENTS.md`](AGENTS.md)
- **Archivo técnico de investigación:** [`docs/research/REPORT.md`](docs/research/REPORT.md) · [`docs/research/API_INVENTORY.md`](docs/research/API_INVENTORY.md) · [`docs/research/VERIFICATION.md`](docs/research/VERIFICATION.md) · [`docs/research/LICENCIAS.md`](docs/research/LICENCIAS.md) · [`docs/research/ARCHITECTURE.md`](docs/research/ARCHITECTURE.md) · [`docs/research/ROADMAP.md`](docs/research/ROADMAP.md)
- **Licencias:** código fuente bajo **MIT** ([`LICENSE`](LICENSE)); datos geoespaciales del IGN / CNIG / SCNE bajo **CC BY 4.0** (Orden FOM/2807/2015, [`NOTICE`](NOTICE)).
