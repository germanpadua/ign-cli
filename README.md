# ign-cli

CLI *agent-first* en Python (`>=3.11`) para consultar los servicios geoespaciales oficiales de España (**IGN**, **CNIG** e **IDEE**) con salida JSON estable, códigos de salida predecibles y atribución CC BY 4.0 obligatoria por producto.

> **Proyecto comunitario no oficial:** `ign-cli` no está afiliado, patrocinado ni avalado por el Instituto Geográfico Nacional (IGN), el Centro Nacional de Información Geográfica (CNIG) ni el Sistema Cartográfico Nacional (SCNE).
>
> **Solo lectura y sin claves:** no requiere cuentas, ni API keys, ni LLMs internos, ni infraestructura propia. No automatiza descargas del Centro de Descargas protegidas por reCAPTCHA (p. ej. teselas LiDAR LAZ).

---

## Requisitos e instalación

- **Python:** `>= 3.11` (compatible con Linux y macOS).
- **Dependencias del núcleo:** únicamente `click>=8.1`, `httpx>=0.27` y biblioteca estándar (sin `geopandas`, `rasterio`, `gdal`, `pdal`, `owslib`, `typer`, `pydantic`, `rich` ni `Pillow`).

```bash
# Instalación pública desde la última etiqueta publicada en GitHub (v0.1.1)
uv tool install git+https://github.com/germanpadua/ign-cli@v0.1.1
pipx install git+https://github.com/germanpadua/ign-cli@v0.1.1
pip install git+https://github.com/germanpadua/ign-cli@v0.1.1

# Desarrollo local
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

---

## Inicio rápido y comandos (v0.1.x)

| Comando | Qué hace | Ejemplo |
|---|---|---|
| `elevation` | Altitud de punto(s), GeoJSON `--points` o estadísticas `--bbox --stats` | `ign elevation --lat 36.84 --lon -2.46` |
| `profile` | Perfil de elevación entre dos puntos (`LAT,LON`) | `ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100` |
| `bounds` | Límites administrativos (`skipGeometry=true` por defecto; `--out` implica `--geometry`) | `ign bounds --name "Almería" --level municipio` |
| `map` | Imagen de mapa base (`ign-base`) u ortofoto (`pnoa`) vía WMS 1.3.0 | `ign map --bbox -2.50,36.80,-2.42,36.88 --size 512x512 --out mapa.png` |
| `ortho` | Ortofoto PNOA actual, histórica (`--year YYYY`) o listado (`--list-years`) | `ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid-2020.jpg` |
| `transform` | Transformación de coordenadas entre CRS (usa `--` con negativos; flags globales antes de `--`) | `ign transform --from 4326 --to 25830 -- -2.46 36.84` |
| `search` | Topónimos oficiales del Nomenclátor (NGBE, coincidencia exacta o `--bbox`) | `ign search "Sierra Nevada" --limit 5` |
| `dem` | Recorte MDT/MDS en GeoTIFF/PNG vía WCS 2.0.1 (auto-transforma 4 esquinas desde 4326) | `ign dem --bbox 439800,4474600,440000,4474800 --crs EPSG:25830 --res 25 --out mdt.tif` |
| `quakes` | Terremotos recientes en España (últimos 10 días, GeoRSS IGN) | `ign quakes --min-mag 3.0 --limit 5` |

---

## Contrato de salida (`stdout`, `stderr`, NDJSON) y opciones globales

- **Opciones globales** (aceptadas **antes o después** de cualquier subcomando; en `transform` siempre antes de `--`):
  `--format json|pretty|ndjson`, `--timeout SEG`, `--retries N`, `--no-cache`, `--cache-dir DIR`, `--crs EPSG:4326|EPSG:25830|CRS84`, `--provenance`, `--dry-run`, `-q/--quiet`, `-v/--verbose`, `--help` (`--version` solo en la raíz `ign --version`).
- **`stdout` (`--format json|pretty`):** un único objeto JSON por invocación. Ejemplo basado en la respuesta real de `api-processes.idee.es` para Almería (`17.26099967956543` m):

```json
{
  "command": "elevation",
  "ok": true,
  "results": [
    {"lat": 36.84, "lon": -2.46, "elevation_m": 17.26, "status": "ok"}
  ],
  "meta": {
    "source": "api-processes.idee.es",
    "attribution": "CC-BY 4.0 scne.es",
    "retrieved_at": "2026-12-17T07:03:49Z",
    "cached": false,
    "elapsed_ms": 1614,
    "crs": "EPSG:4326"
  }
}
```

- **Contrato `--format ndjson`:** emite una línea JSON independiente por cada elemento de `results`, inyectando `"attribution"` en cada línea para preservar el reconocimiento CC BY 4.0.
- **`stderr`:** en caso de error (incluyendo con `--verbose` o `Ctrl-C`), `stderr` emite un único objeto JSON válido:

```json
{"error":{"code":"USAGE","message":"El parámetro --name no puede estar vacío."}}
```

### Códigos de salida

| Código | Significado |
|---|---|
| `0` | Éxito (`ok: true`) |
| `1` | Error interno inesperado (`INTERNAL`) |
| `2` | Uso incorrecto o error de escritura local (`USAGE`) |
| `3` | Sin datos / fuera de cobertura (`NO_DATA`) |
| `4` | Error de red o timeout (`NETWORK` / `TIMEOUT`) |
| `5` | Error upstream (HTTP 5xx, error lógico/XML dentro de HTTP 200 o redirección no autorizada) |
| `6` | Bloqueado o limitado (`403` / `429`) |
| `7` | Cambio de esquema, `Content-Type` inesperado o imagen/ráster truncado (`SCHEMA_CHANGED`) |
| `130` | Interrumpido por usuario (`Ctrl-C`, `INTERRUPTED`) |

---

## Coordenadas, CRS y escrituras locales (`--out` / `--force`)

- **Orden de coordenadas:**
  - `--lat` / `--lon`: valores separados en grados.
  - `--from` / `--to` en `profile`: `LAT,LON` (p. ej. `37.0945,-3.3960`).
  - `--bbox`: siempre `minlon,minlat,maxlon,maxlat` en CRS geográfico (`minx,miny,maxx,maxy` en `EPSG:25830`). Internamente `ign-cli` invierte a `lat,lon` cuando el estándar WMS 1.3.0 con `EPSG:4326`/`EPSG:4258` lo exige.
- **Sistemas de referencia (`--crs`):** por defecto `EPSG:4326`. `elevation`, `profile`, `bounds` y `search` esperan CRS geográfico (`EPSG:4326`, `EPSG:4258`, `CRS84`); `dem` admite `EPSG:25830` directo o geográfico (transformando las 4 esquinas a `EPSG:25830`).
- **Escrituras locales (`--out`, `--force`):** solo escriben en disco los comandos con `--out` (`bounds`, `map`, `ortho`, `dem`). Toda descarga pasa validación estructural (PNG/JPEG/TIFF o GeoJSON) **antes** de escribir mediante fichero temporal + `os.replace`. Si el destino existe y no se pasa `--force`, falla antes de consultar la red (código `2`); si la descarga falla, el fichero previo permanece intacto.

---

## Caché, privacidad y uso responsable de los servicios

- **Ubicación y contenido de la caché:** `$IGN_CLI_CACHE_DIR`, `$XDG_CACHE_HOME/ign-cli` o `~/.cache/ign-cli`. Almacena únicamente respuestas válidas de texto/JSON/XML en pares `<sha256>.bin` + `<sha256>.meta.json` con su `created_at` original (TTL: 30 días para elevación/perfil/límites/topónimos, 24 h para `GetCapabilities`, 5 min para `quakes`). Las descargas binarias con `--out` no se cachean. Las entradas que fallan validación de esquema se invalidan automáticamente.
- **Desactivar o limpiar la caché:** pasa `--no-cache` (o `IGN_CLI_NO_CACHE=1`), o borra el directorio `~/.cache/ign-cli`.
- **Privacidad:** las coordenadas, topónimos o términos de búsqueda se envían directamente a los endpoints públicos oficiales del IGN / CNIG / IDEE. `ign-cli` no envía telemetría ni pasa datos a terceros intermedios.
- **Uso responsable:** peticiones secuenciales por defecto con pausa de cortesía (`0.5 s`) entre lotes/páginas, timeout de `30 s` y máximo `2` reintentos con backoff exponencial respetando `Retry-After`.

---

## Límites conocidos y estado de MCP

- **WMS (`map`, `ortho`) y WCS (`dem`):** máximo `4096×4096 px`. En `ortho` (tanto PNOA actual como `--year`), las teselas uniformes/vacías sin cobertura se detectan inspeccionando el contenido decodificado en stdlib (`src/ign_cli/images.py`): coeficientes DC/AC de bloques MCU en **JPEG baseline (`SOF0`, 8 bits)** y píxeles/canal alfa en **PNG no entrelazado de 8 bits** (`color_type` 0, 2, 3, 4 y 6), devolviendo `NO_DATA` (código `3`) sin crear fichero. Limitaciones conocidas de esta detección: no aplica a JPEG progresivo/aritmético (`SOF1`/`SOF2`), PNG entrelazado (`Adam7`) o de profundidad distinta de 8 bits (no se marcan como vacíos); a tamaño `1×1` px opaco no es posible distinguir un píxel blanco válido de uno sin cobertura (un `1×1` con alfa `0` sí se marca como vacío); y una tesela vacía con artefactos de compresión o texto de marca de agua no uniforme tampoco se clasifica como uniforme.
- **Nomenclátor (`search`):** `api-features.ign.es` ignora `q=` y realiza coincidencia exacta sobre `etiqueta=`. Usa `--bbox` para búsquedas espaciales.
- **Límites administrativos (`bounds`):** envía `skipGeometry=true` por defecto y limita la paginación a 20 páginas con verificación de origen `https://api-features.ign.es`.
- **Sismología (`quakes`):** el feed GeoRSS oficial cubre únicamente los últimos 10 días (`--last` admite `1d..10d`) y los timestamps del catálogo se emiten en UTC.
- **LiDAR / Centro de Descargas CNIG:** no existe recorte de nubes de puntos por bbox; la descarga LAZ exige reCAPTCHA v3 y queda fuera de alcance.
- **MCP:** no implementado en la serie `v0.1.x` (previsto para `v0.2`/`v1.0` como `ign mcp` de solo lectura por stdio).

---

## Licencias, atribución y documentación

- **Código fuente:** licencia **MIT** ([`LICENSE`](LICENSE)).
- **Datos geoespaciales:** propiedad del IGN / CNIG / SCNE bajo **CC BY 4.0** (Orden FOM/2807/2015, [`NOTICE`](NOTICE)). Toda respuesta incluye `meta.attribution` (o `"attribution"` en NDJSON) con la fórmula literal correspondiente (p. ej. `"PNOA 2020 CC-BY 4.0 scne.es"`, `"MDT25-cob2 2015-2021 CC-BY 4.0 scne.es"`, `"CC-BY 4.0 scne.es"`).
- **Pruebas:**
  - Offline (sin red): `.venv/bin/pytest -q` · `.venv/bin/ruff check src tests` · `.venv/bin/mypy src`
  - Live (opt-in bajo demanda): `IGN_CLI_LIVE=1 .venv/bin/pytest -m live -q`
- **Documentación y materiales históricos:** [`docs/USAGE.md`](docs/USAGE.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`SECURITY.md`](SECURITY.md) · [`CHANGELOG.md`](CHANGELOG.md) · [`AGENTS.md`](AGENTS.md) · [`PLAN.md`](PLAN.md). La investigación técnica previa se conserva intacta en [`REPORT.md`](REPORT.md), [`API_INVENTORY.md`](API_INVENTORY.md), [`VERIFICATION.md`](VERIFICATION.md), [`LICENCIAS.md`](LICENCIAS.md), [`REFORMA_DIGITAL.md`](REFORMA_DIGITAL.md), `probes/` y `samples/` ([`CLI_SPEC.md`](CLI_SPEC.md) es histórico).
