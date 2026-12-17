# ign-cli

CLI *agent-first* en Python (`>=3.11`) para consultar los servicios geoespaciales oficiales de España (**IGN**, **CNIG** e **IDEE**) con salida JSON estable, códigos de salida predecibles y atribución CC BY 4.0 obligatoria por producto.

> **Proyecto comunitario no oficial:** `ign-cli` no está afiliado, patrocinado ni avalado por el Instituto Geográfico Nacional (IGN), el Centro Nacional de Información Geográfica (CNIG) ni el Sistema Cartográfico Nacional (SCNE).
>
> **Solo lectura y sin claves:** no requiere cuentas, ni API keys, ni LLMs internos, ni infraestructura propia. No automatiza descargas del Centro de Descargas protegidas por reCAPTCHA (p. ej. teselas LiDAR LAZ).

---

## Instalación

Dependencias del núcleo: únicamente `click>=8.1`, `httpx>=0.27` y biblioteca estándar (sin `geopandas`, `rasterio`, `gdal` ni `pdal`).

```bash
# Con uv
uv tool install git+https://github.com/germanpadua/ign-cli

# Con pipx
pipx install git+https://github.com/germanpadua/ign-cli

# Desarrollo local
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

---

## Comandos (v0.1.0)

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

## Contrato de salida y opciones globales

- **`stdout`:** un único objeto JSON `{"command": "...", "ok": true, "results": [...], "meta": {"source": "...", "attribution": "...", "retrieved_at": "...", "cached": false, "elapsed_ms": 0}}`.
- **`--format ndjson`:** emite una línea JSON por elemento de `results`, incluyendo `"attribution"` en cada línea.
- **`stderr`:** errores siempre en JSON `{"error": {"code": "...", "message": "...", ...}}`.
- **Opciones globales** (aceptadas **antes o después** de cualquier subcomando; en `transform` siempre antes de `--`):
  `--format json|pretty|ndjson`, `--timeout SEG`, `--retries N`, `--no-cache`, `--cache-dir DIR`, `--crs EPSG:4326|EPSG:25830|CRS84`, `--provenance`, `--dry-run`, `-q/--quiet`, `-v/--verbose`, `--help` (`--version` solo en la raíz `ign --version`).

### Códigos de salida

| Código | Significado |
|---|---|
| `0` | Éxito (`ok: true`) |
| `1` | Error interno inesperado |
| `2` | Uso incorrecto (argumentos, CRS, `--bbox`, `--out` existente o error de escritura local) |
| `3` | Sin datos / fuera de cobertura (`NO_DATA`) |
| `4` | Error de red o timeout (`NETWORK` / `TIMEOUT`) |
| `5` | Error del servicio upstream (HTTP 5xx o error XML/JSON dentro de HTTP 200) |
| `6` | Bloqueado o limitado (`403` / `429`) |
| `7` | Cambio de esquema o `Content-Type` inesperado (`SCHEMA_CHANGED`) |
| `130` | Interrumpido por usuario (`Ctrl-C`) |

---

## Límites conocidos de los servicios

- **WMS (`map`, `ortho`) y WCS (`dem`):** máximo `4096×4096 px` por petición. En `ortho --year`, las teselas históricas sin cobertura se detectan mediante una **heurística de tamaño relativo** (`286 + 0.01·W·H` para `W·H >= 16`) que captura los blancos habituales (p. ej. `379 B` a `128×128`) devolviendo `NO_DATA` (código `3`) sin crear fichero; teselas vacías con ruido o de mayor entropía (o `1×1` px, donde el servidor devuelve `285 B` con y sin datos) pueden no ser distinguibles solo por tamaño.
- **Nomenclátor (`search`):** `api-features.ign.es` ignora `q=` y realiza coincidencia exacta sobre `etiqueta=`. Usa `--bbox` si buscas por área.
- **Límites administrativos (`bounds`):** por defecto envía `skipGeometry=true` (p. ej. `2,2 KB` frente a `3,76 MB` para Almería) y solo admite CRS geográfico en `--bbox`.
- **Sismología (`quakes`):** el feed GeoRSS cubre únicamente los últimos 10 días y los filtros se aplican en cliente.
- **LiDAR / Centro de Descargas CNIG:** no existe servicio de recorte de nubes de puntos por bbox; la descarga LAZ exige reCAPTCHA v3 y queda fuera de automatización.

---

## Licencias y atribución

- **Código fuente:** licencia **MIT** ([`LICENSE`](LICENSE)).
- **Datos geoespaciales:** propiedad del IGN / CNIG / SCNE bajo **CC BY 4.0** (Orden FOM/2807/2015, [`NOTICE`](NOTICE)). Toda respuesta incluye `meta.attribution` con la fórmula literal correspondiente (p. ej. `"PNOA 2020 CC-BY 4.0 scne.es"`, `"MDT25-cob2 2015-2021 CC-BY 4.0 scne.es"`, `"CC-BY 4.0 scne.es"`).

---

## Documentación, pruebas e investigación

- Guía ampliada: [`docs/USAGE.md`](docs/USAGE.md) · Plan: [`PLAN.md`](PLAN.md) · Cambios: [`CHANGELOG.md`](CHANGELOG.md) · Convenciones: [`AGENTS.md`](AGENTS.md)
- Tests offline: `.venv/bin/pytest -q` (`ruff check src tests`, `mypy src`)
- Tests live (opt-in): `IGN_CLI_LIVE=1 .venv/bin/pytest -m live -q`
- Investigación técnica original (conservada intacta): [`REPORT.md`](REPORT.md), [`API_INVENTORY.md`](API_INVENTORY.md), [`VERIFICATION.md`](VERIFICATION.md), [`LICENCIAS.md`](LICENCIAS.md), [`REFORMA_DIGITAL.md`](REFORMA_DIGITAL.md), `probes/` y `samples/` (nota: [`CLI_SPEC.md`](CLI_SPEC.md) es un documento histórico de la fase de investigación).
