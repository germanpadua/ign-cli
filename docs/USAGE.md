# Guía de uso de `ign-cli` (v0.1)

CLI *agent-first* en Python `>=3.11` (licencia MIT) para consultar servicios geoespaciales oficiales de España (IGN, CNIG, IDEE) sin cuentas, sin claves y sin LLMs internos.

> **Aviso:** proyecto comunitario no oficial, no afiliado ni avalado por el IGN, CNIG ni SCNE.  
> **Archivo histórico:** la documentación técnica de investigación previa está archivada en [`docs/research/`](research/REPORT.md).

---

## Instalación local

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/ign --version
```

Dependencias del núcleo: únicamente `click>=8.1`, `httpx>=0.27` y biblioteca estándar.

---

## Contrato de salida y opciones globales

- **`stdout`:** un único objeto JSON `{command, ok, results, meta}` con `meta.attribution` obligatorio (CC BY 4.0 `scne.es`).
- **`--format ndjson`:** emite una línea JSON por elemento de `results`, incluyendo `"attribution"` en cada línea.
- **`stderr`:** errores siempre en JSON `{"error":{"code","message",...}}`. Con `--verbose` (salvo `--quiet`), las respuestas exitosas emiten `{"diagnostics":[...]}` en `stderr` y los errores añaden `"diagnostics":[...]` en el mismo objeto JSON.
- **Opciones globales** (válidas **antes o después** de cualquier subcomando; en `transform` siempre antes de `--`):
  `--format json|pretty|ndjson`, `--timeout SEG`, `--retries N`, `--no-cache`, `--cache-dir DIR`, `--crs EPSG:4326|EPSG:25830|CRS84`, `--provenance`, `--dry-run`, `-q/--quiet`, `-v/--verbose`, `--help` (`--version` solo en la raíz `ign --version`).

### Códigos de salida

| Código | Significado |
|---|---|
| `0` | Éxito (`ok: true`) |
| `1` | Error interno inesperado |
| `2` | Uso incorrecto (argumentos, CRS, `--bbox`, `--out` existente o error de escritura local) |
| `3` | Sin datos / fuera de cobertura (`NO_DATA`) |
| `4` | Error de red o timeout (`NETWORK` / `TIMEOUT`) |
| `5` | Error del servicio upstream (HTTP 5xx o error XML/JSON en HTTP 200) |
| `6` | Bloqueado o limitado (`403` / `429`) |
| `7` | Cambio de esquema o `Content-Type` inesperado (`SCHEMA_CHANGED`) |
| `130` | Interrumpido por usuario (`Ctrl-C`) |

---

## Comandos del MVP (v0.1)

| Comando | Descripción | Ejemplo |
|---|---|---|
| `elevation` | Altitud de punto(s), GeoJSON `--points` o `--bbox --stats` | `ign elevation --lat 36.84 --lon -2.46` |
| `profile` | Perfil de elevación entre dos puntos (`LAT,LON`) | `ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100` |
| `bounds` | Límites administrativos (`skipGeometry=true` por defecto; `--out` implica `--geometry`; solo CRS geográfico) | `ign bounds --name "Almería" --level municipio` |
| `map` | Mapa base (`ign-base`) u ortofoto (`pnoa`) vía WMS 1.3.0 (`1..4096 px`) | `ign map --bbox -2.50,36.80,-2.42,36.88 --size 512x512 --out mapa.png` |
| `ortho` | Ortofoto PNOA actual, histórica (`--year YYYY`) o listado (`--list-years`) | `ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid-2020.jpg` |
| `transform` | Transformación de coordenadas (usar `--` antes de valores negativos; flags globales antes de `--`) | `ign transform --from 4326 --to 25830 -- -2.46 36.84` |
| `search` | Topónimos NGBE (`etiqueta=` coincidencia exacta o `--bbox`) | `ign search "Sierra Nevada" --limit 5` |
| `dem` | Recorte MDT/MDS en GeoTIFF/PNG vía WCS 2.0.1 (auto-transforma 4 esquinas si entra en 4326) | `ign dem --bbox 439800,4474600,440000,4474800 --crs EPSG:25830 --res 25 --out mdt.tif` |
| `quakes` | Terremotos recientes en España (últimos 10 días, GeoRSS IGN) | `ign quakes --min-mag 3.0 --limit 5` |

---

## Licencias y atribución

- El código fuente es **MIT** ([`LICENSE`](../LICENSE)).
- Los datos geoespaciales pertenecen al IGN / CNIG / SCNE y se rigen por **CC BY 4.0** ([`NOTICE`](../NOTICE), Orden FOM/2807/2015).
- No se automatizan descargas del Centro de Descargas del CNIG protegidas por reCAPTCHA.
