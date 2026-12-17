# CLI_SPEC — interfaz de `ign-cli`

Versión objetivo: **v0.1 (MVP)**. Diseñada para que la invoque un agente sin leer ayuda y para que
un humano la use cómodamente. Todo lo aquí especificado está respaldado por las pruebas de
[`VERIFICATION.md`](VERIFICATION.md); lo que no está verificado va marcado.

## 0. Principios

1. **Los datos van a stdout; los diagnósticos y errores, a stderr.** Nada de logs en stdout.
2. **JSON por defecto** (en stdout no interactivo) y `--pretty` para tabla legible; `--ndjson` para
   lotes. Un solo documento JSON por invocación; nunca texto decorativo mezclado.
3. **Códigos de salida estables** (tabla §7). Jamás un `0` si la respuesta no trae datos: los errores
   del IGN llegan a veces con HTTP 200 dentro del cuerpo y eso se mapea a código ≠ 0.
4. **Sin claves, sin cuenta, sin telemetría.** Solo lectura. El ChatGPT no se entera: no hay envíos.
5. **Cada respuesta lleva procedencia y atribución** (`attribution`, `source`, `retrieved_at`).
6. **Cortesía por defecto**: timeout 30 s, 2 reintentos con espera exponencial, User-Agent
   `ign-cli/<versión> (https://github.com/<autor>/ign-cli)`, caché local con TTL.
7. **Sin dependencias geoespaciales pesadas**: `click`, `httpx`, stdlib. Extras opcionales `[geo]` y
   `[lidar]`.

## 1. Invocación y opciones globales

```
ign [OPCIONES GLOBALES] <comando> [OPCIONES DEL COMANDO] [ARGUMENTOS]
```

| Opción | Efecto |
|---|---|
| `--format json\|pretty\|ndjson` | Formato de salida (por defecto `json` si stdout no es TTY; `pretty` si es TTY) |
| `--out PATH` | Escribe el resultado en fichero (datos binarios van aquí; stdout queda vacío o con un JSON de resumen) |
| `--quiet`, `-q` | Solo errores |
| `--verbose`, `-v` | Añade tiempos y peticiones a stderr (nunca a stdout) |
| `--timeout SEGUNDOS` | Por petición (defecto 30) |
| `--retries N` | Reintentos ante 429/502/503/504 y timeouts (defecto 2) |
| `--no-cache` / `--cache-dir PATH` | Desactiva o cambia la caché (§6) |
| `--provenance` | Añade bloque `provenance` ampliado (URL exacta, tamaño, tiempo, fecha) |
| `--crs EPSG:4326\|EPSG:25830` | Sistema de referencia de **entrada** cuando aplica (defecto 4326) |
| `--dry-run` | No ejecuta la petición: imprime método, URL y tamaño estimado si se conoce |
| `--version`, `--help` | Versión y ayuda |

Variables de entorno: `IGN_CLI_TIMEOUT`, `IGN_CLI_CACHE_DIR`, `IGN_CLI_NO_CACHE`, `IGN_CLI_CRS`,
`IGN_CLI_LIVE` (solo pruebas). Ninguna variable con secretos: la CLI no los necesita.

## 2. Comandos del MVP

### 2.1 `elevation` — altitud de puntos

```
ign elevation --lat 36.84 --lon -2.46
ign elevation --points puntos.geojson          # FeatureCollection de puntos
ign elevation --bbox -2.50,36.80,-2.42,36.88 --stats   # min/max/avg/std
```

- Una sola petición a `api-processes.idee.es` con WKT (`POINT`/`MULTIPOINT`); con `--points` se
  empaqueta en un único `MULTIPOINT` si cabe, si no en lotes de 100.
- `--bbox` solo admite `--stats` (usa `simplifiedStatistics`).
- Salida: `{"results":[{"lat":36.84,"lon":-2.46,"elevation_m":17.26}],"attribution":"...",...}`.
- `-9999` → `elevation_m: null`, `status: "out_of_coverage"`. `--crs` distinto de 4326 se convierte
  antes (internamente `coordinatesTransform` o pyproj si `[geo]`).

### 2.2 `profile` — perfil de elevación entre dos puntos

```
ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100
```

- Lat,lon (o `--crs 25830` en metros). Construye `MULTIPOINT` WKT con **coma y espacio** (obligatorio).
- `--distance` en metros (25-500; defecto 50). Salida: `{"profile":[{"dist_m":0,"lat":...,"lon":...,"elevation_m":...}, ...],"stats":{...},"attribution":"..."}`.

### 2.3 `transform` — transformación de coordenadas

```
ign transform --from 4326 --to 25830 -2.46 36.84
ign transform --from 4326 --to 25830 --stdin        # una línea por punto
```

- Un punto por petición en el servicio remoto (se itera). `--bulk` usa `[geo]` (pyproj) si está
  instalado; si no, error explicativo.
- Salida: `{"x":548147.76,"y":4077259.33,"from":4326,"to":25830}` (ENU orden x,y o lat,lon según
  el estándar del target; JSON con nombres `x`/`y`).

### 2.4 `bounds` — límites administrativos

```
ign bounds --name "Almería" --level municipio
ign bounds --name "Almería" --level provincia --geometry --out almeria.geojson
```

- `--level` ∈ `municipio|provincia|comunidad|auto` (defecto `auto`: lista coincidencias con su nivel).
- **Por defecto solo propiedades** (sin geometría): las geometrías son enormes (3,76 MB para Almería).
  `--geometry` emite GeoJSON completo; `--out` lo escribe a fichero y en stdout va un resumen.
- Paginación interna con `limit=100` y `offset` del enlace `next`; `--max-features N`.

### 2.5 `toponym` — nomenclátor geográfico

```
ign toponym "Sierra Nevada" --limit 5
```

- Colección `namedplace` de `api-features.ign.es` con `etiqueta=` (exacta) y/o `bbox=`.
- Salida: `{"results":[{"label":"Sierra Nevada","type":"Montaña","ngbe_code":"...","lon":..,"lat":..}]}`.

### 2.6 `geocode` — direcciones (CartoCiudad)

```
ign geocode "Puerta del Sol, Madrid"
ign geocode --reverse 40.41688 -3.70339
ign geocode "Almería" --candidates
```

- `find` por defecto (da coordenadas), `--candidates` para sugerencias (aviso: en `poblacion` puede
  venir `lat=0, lng=0`), `--reverse` usa `reverseGeocode`.
- Salida: `{"results":[{"address":"...","lat":..,"lon":..,"province":"..","municipality":".."}]}`.

### 2.7 `map` — imagen de un bbox (mapa base)

```
ign map --bbox -2.50,36.80,-2.42,36.88 --layer ign-base --size 1024x768 --out almeria.png
```

- `--bbox min-lon,min-lat,max-lon,max-lat` (siempre en ese orden en la CLI; internamente se adapta el
  BBOX lat,lon que exige WMS 1.3 con EPSG:4326).
- `--layer` ∈ `ign-base|ortofoto|historico|mdt|mds|ocupacion` (defecto `ign-base`); `--size` 1-4096
  por lado; `--format png|jpeg`.
- El servicio puede responder **HTTP 200 con un XML de error** o una imagen vacía; se valida el
  `Content-Type` y el tamaño mínimo y se devuelve error `UPSTREAM_ERROR`/`NO_DATA`.
- Salida con `--out`: `{"file":"almeria.png","bytes":622855,"width":1024,"height":768,...}`.

### 2.8 `ortho` — ortofoto actual o histórica

```
ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid-2020.jpg
ign ortho --bbox -3.72,40.40,-3.68,40.43 --list-years
```

- `--year` mapea a `PNOA{year}` en `pnoa-historico` (capas disponibles: 2004..2024); `--list-years`
  consulta `GetCapabilities` (o usa una lista embebida con fecha) y devuelve los años.
- Años sin cobertura devuelven a veces una imagen de ~379 B: se detectan y se marca `"available": false`.

### 2.9 `quakes` — terremotos recientes

```
ign quakes --min-mag 3 --limit 10
```

- Parseo del GeoRSS (últimos 10 días). `--last 7d` filtra en cliente (el feed no lo permite).
- Salida: `{"events":[{"time":"...","magnitude":3.6,"place":"GOLFO DE CÁDIZ","lat":36.61,"lon":-7.38,"url":"..."}]}`.

### 2.10 Otros de fácil inclusión (segunda mitad de v0.1)

- `ign stats --bbox ...` — estadísticas de elevación de un área (`simplifiedStatistics`).
- `ign dem --bbox ... --res 5|25 --out dem.tif` — WCS `GetCoverage`, límite 4096 px (si el bbox no
  cabe, error claro con el tamaño calculado).
- `ign landcover --bbox ...` (CORINE por WFS) — v0.2.
- `ign lidar locate --bbox ...` (listado del Centro de Descargas, HTML) — v0.2.

## 3. Convenciones de coordenadas y geometría

- CLI: **lon,lat** en `--bbox`, **lat,lon** en `--from/--to` (se indica en la ayuda con ejemplo), o
  `--crs 25830` para metros. Es una de las mayores fuentes de error; la ayuda debe ser explícita.
- `--bbox` siempre `minlon,minlat,maxlon,maxlat`; validar rangos y que min<max.
- GeoJSON de salida siempre `EPSG:4326` salvo `--crs`; se incluye `"crs"` en el JSON aunque sea 4326.
- Precisión por defecto: 6 decimales grados, 2 decimales metros.

## 4. Contrato de respuesta (JSON)

Envoltorio común para comandos de datos:

```json
{
  "command": "elevation",
  "ok": true,
  "results": [],
  "meta": {
    "source": "api-processes.idee.es",
    "attribution": "CC-BY 4.0 scne.es",
    "retrieved_at": "2026-12-17T07:03:49Z",
    "cached": false,
    "elapsed_ms": 1614
  }
}
```

- `attribution` es **obligatoria** en toda respuesta que devuelva datos derivados (texto literal por
  producto, según [`LICENCIAS.md`](LICENCIAS.md) §2.2; el usuario puede añadir prefijo "Obra derivada de").
- `--provenance` añade `meta.request` (`method`, `url`, `bytes`, `http_status`).
- Los comandos con `--out` devuelven `results` con metadatos del fichero, nunca el binario.

## 5. Errores

Los errores se escriben en **stderr** como un objeto JSON (siempre, también en modo `pretty`) y
nada en stdout. Forma:

```json
{"error":{"code":"UPSTREAM_ERROR","message":"El servicio rechazó la petición","detail":"InvalidParameterValue: Error updating job","hint":"getElevation solo acepta WKT (formato=wkt)","upstream":{"http_status":200,"service":"api-processes.idee.es"}}}
```

Códigos: `USAGE`, `NO_DATA`, `NOT_FOUND`, `NETWORK`, `TIMEOUT`, `UPSTREAM_ERROR`, `RATE_LIMITED`,
`BLOCKED` (403/reCAPTCHA), `SCHEMA_CHANGED` (respuesta no esperada), `UNSUPPORTED`, `INTERNAL`.

## 6. Caché local

- Directorio: `$XDG_CACHE_HOME/ign-cli` o `~/.cache/ign-cli` (sobrescribible con `--cache-dir`).
- Clave: `sha256(método + url + parámetros normalizados)`. Entrada: JSON/bytes + meta (fecha, TTL).
- TTL por tipo: elevación/perfil 30 días (el terreno cambia poco), límites/topónimos 30 días,
  geocódigo 7 días, imágenes 7 días, terremotos 5 minutos, catálogos/GetCapabilities 1 día.
- `--no-cache` no lee ni escribe. La caché nunca guarda errores. `ign cache info|clear` en v0.2.

## 7. Códigos de salida

| Código | Significado | Ejemplos |
|---|---|---|
| 0 | OK, con datos | elevación devuelta |
| 1 | Error interno inesperado | bug |
| 2 | Uso incorrecto | `--bbox` mal formado, falta `--lat` |
| 3 | Sin datos / no encontrado | coordenada fuera de cobertura, año sin ortofoto, sin coincidencias |
| 4 | Red / timeout | DNS, conexión, timeout agotado |
| 5 | Error del servicio | HTTP 5xx, o HTTP 200 con `ServiceExceptionReport`/`InvalidParameterValue` |
| 6 | Bloqueado o limitado | 403, 429 con `Retry-After` agotado, reCAPTCHA requerido |
| 7 | La API cambió | JSON sin el campo esperado, Content-Type inesperado |
| 130 | Interrumpido (Ctrl-C) | — |

Coherente con renfe-cli (0/1/2/3/5/7) y vinted-cli (0-7 + 130), que son las referencias de Reforma Digital.

## 8. Rendimiento y cortesía

- Peticiones secuenciales por defecto; `--concurrency` no en v0.1.
- Entre peticiones de un mismo comando (paginación, lotes): pausa de 0,4 s.
- Reintentos: solo 429/502/503/504 y timeout; backoff 1 s, 2 s, 4 s; respetar `Retry-After`.
- Nunca reintentar errores de validación (HTTP 200 + InvalidParameterValue) ni 403.

## 9. Ejemplos reales (2026-12-17)

```console
$ ign elevation --lat 36.84 --lon -2.46
{"command":"elevation","ok":true,"results":[{"lat":36.84,"lon":-2.46,"elevation_m":17.26}],"meta":{...}}

$ ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100 --format ndjson
{"dist_m":0,"lat":37.0945,"lon":-3.396,"elevation_m":2215.4}
...

$ ign bounds --name "Almería" --level municipio
{"results":[{"name":"Almería","level":"municipio","id":"1174544","national_code":"34010404013"}]}

$ ign map --bbox -2.50,36.80,-2.42,36.88 --layer ign-base --size 1024x768 --out almeria.png
{"results":[{"file":"almeria.png","bytes":622855,"width":1024,"height":768,"content_type":"image/png"}]}
```

## 10. MCP (v1.0, misma capa de servicios)

- `ign mcp` arranca un servidor MCP por stdio con una herramienta por comando (`elevation`,
  `profile`, `bounds`, `geocode`, `map` como recurso, etc.), solo lectura (`readOnlyHint: true`),
  sin argumentos en telemetría (no hay telemetría).
- Herramientas en castellano con descripciones cortas (gana el agente local), JSON de retorno igual
  que la CLI. `ign mcp --list-tools` para depuración. Distribución: dentro del mismo paquete con el
  extra `[mcp]` (MCP SDK oficial, `mcp` en PyPI).
- No hay MCP en v0.1: primero CLI (PR pequeña), después el MCP.
