# ROADMAP — `ign-cli`

Tres entregas, cada una con PR propia (para caber en la revisión de Reforma Digital, ~1.500 líneas
por PR). Esfuerzo estimado en horas de trabajo humano; con un agente al mando y revisión humana, las
sesiones son 2-3 veces más rápidas pero el calendario lo marca la revisión, no la escritura. Fecha de
partida sugerida: enero 2027.

---

## v0.1 — MVP (2-3 semanas a tiempo parcial · 50-75 h)

**Objetivo:** un CLI honesto que resuelva las cinco preguntas diarias de un agente (¿qué altura?,
¿qué perfil?, ¿qué límites?, ¿dónde está ese topónimo?, ¿cómo se ve ese bbox?) con JSON estable y
atribución, sin cuenta y sin dependencias pesadas.

### Funcionalidades y prioridad

| # | Comando | Servicio | Dificultad | Dependencias |
|---|---|---|---|---|
| 1 | `elevation` (punto, lote, `--stats`) | `api-processes` getElevation + simplifiedStatistics | Baja | click, httpx |
| 2 | `profile` | `api-processes` elevationProfile | Baja | click, httpx |
| 3 | `transform` | `api-processes` coordinatesTransform | Muy baja | click, httpx |
| 4 | `bounds` | `api-features.ign.es` administrativeunit/boundary | Media | click, httpx |
| 5 | `toponym` | `api-features.ign.es` namedplace | Baja | click, httpx |
| 6 | `geocode` (find/reverse/candidates) | CartoCiudad | Baja | click, httpx |
| 7 | `map` (ign-base/ortofoto, WMS) | WMS IGN | Media | click, httpx |
| 8 | `ortho` (actual y `--year`, `--list-years`) | WMS/WMTS pnoa-ma, pnoa-historico | Media | click, httpx |
| 9 | `quakes` | GeoRSS sismología | Baja | click, httpx (parser XML) |
| 10 | `dem` (MDT/MDS por bbox, WCS) | WCS servicios.idee.es / wcs-mds | Media | click, httpx |

**Dependencias:** `click`, `httpx`, stdlib. Extras opcionales `[geo]` (pyproj, shapely) y `[dev]`
(pytest, respx, ruff, mypy). Nada de geopandas/rasterio/gdal/pdal/owslib/typer.

### Fuera de v0.1

MCP (`ign mcp`), caché de datos compleja (basta la de respuestas), `landcover`, `lidar locate`,
`datasets`, objetos GeoJSON de entrada en `--points` (v0.1 acepta GeoJSON de puntos porque es trivial
con `json`), lotes concurrentes, `--crs` distinto de 4326/25830.

### Riesgos

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| `getElevation`/`profile` cambian reglas WKT | Baja | Alto | Tests de contrato + fixture; error con `hint` |
| Los errores HTTP 200 con XML/JSON confunden al agente | Alta | Medio | Validación de cuerpo en `http.py`; doc de errores |
| `bounds` genera geometrías enormes | Segura | Medio | Por defecto sin geometría; `--geometry` explícito; paginación con `limit=100` |
| WCS 4096 px excede con bboxes grandes | Media | Medio | Cálculo previo, error con sugerencia |
| Históricos con años vacíos (379 B) | Alta | Bajo | Detección por tamaño y marca `available:false` |
| Revisión de mantenedores lenta | Alta | Medio | PR pequeña, convención de Reforma Digital, coordinarse antes |

### Criterios de aceptación

1. `ign --version` y `ign --help` funcionan; ayuda con ejemplos reales por comando.
2. Los 10 comandos devuelven JSON a stdout con el envoltorio `{command, ok, results, meta}` y
   `meta.attribution` no vacío.
3. Todos los códigos de salida de `CLI_SPEC.md` §7 se ejercitan en tests; errores solo por stderr.
4. Con el servidor sin red, los tests unitarios pasan; con `IGN_CLI_LIVE=1`, al menos un test live por
   comando pasa contra los servicios reales (y se ve su fecha).
5. `uvx ign-cli elevation --lat 36.84 --lon -2.46` funciona desde un entorno limpio.
6. README: qué es, qué no es (no oficial, sin descargas CNIG automatizadas), instalación, tabla de
   comandos con un ejemplo real, códigos de salida, atribución, límites.
7. CI verde en 3.11-3.13 (Linux) y 3.12 (macOS); `ruff` y `mypy` limpios.
8. Licencia MIT y `AGENTS.md` con las convenciones del repo.
9. Ninguna dependencia fuera de `click`, `httpx` y stdlib en el núcleo (`pip install ign-cli` < 1 MB).
10. `--dry-run` de `map`, `ortho` y `dem` imprime URL y tamaño estimado sin pedir nada.

---

## v0.2 — CLI geoespacial avanzada (4-6 días · 20-30 h)

| Funcionalidad | Detalle | Dificultad | Dependencias | Riesgo |
|---|---|---|---|---|
| `lidar locate` | Listado de teselas LAZ que intersectan un bbox vía POST `archivosSerie` (HTML, 20 filas/página). Salida JSON normalizada (nombre, sec, tamaño, año, resolución) | Alta (HTML) | click, httpx (parser HTML con `html.parser`/regex robusta) | Endpoint interno no documentado; puede cambiar |
| `landcover` | CORINE por WFS/API-Features (`ocupacion-suelo`), y `datasets search` para SIOSE | Media | click, httpx | Confundir CORINE con SIOSE (documentar) |
| `datasets search` / `info` | Catálogo del Centro de Descargas (series, ficheros) + ATOM `ds.es.xml` | Media | click, httpx | HTML 230 KB; paginar |
| `ortho --list-layers` | `GetCapabilities` de `pnoa-historico` y Fototeca | Baja | httpx (XML) | Capabilities grandes (117 KB, 181 capas) |
| `dem --clip` con ráster | Opcional con extra `[raster]` (rasterio) | Media | opcional rasterio | Peso del extra; no en núcleo |
| `--points FILE` GeoJSON + lotes grandes | Trocear MULTIPOINT en lotes de 100 | Baja | — | Límites desconocidos del servicio (probar) |
| `ign cache info|clear` | Gestión de caché | Baja | — | — |
| `address` / `postcode` (direcciones IDEE) | Colecciones de direcciones y códigos postales de `api-features.idee.es` | Media | click, httpx | Muchas colecciones; elegir 1-2 |
| `solar` (radiación) | `api-processes` radiacion_solar | Media | click, httpx | Entrada compleja; utilidad baja |
| Espejo/`--endpoint` | Config de host base para WMS/WCS | Baja | — | — |

**Riesgo principal:** depender de dos endpoints HTML (listado y catálogo) que el CNIG no documenta. Se
mitiga aislando el adaptador, fechando fixtures y degradando a error `UPSTREAM_ERROR` sin romper el resto.

**Criterios de aceptación v0.2:** `lidar locate --bbox` devuelve JSON con teselas reales del ejemplo de
Madrid (1 fila al menos, 69,39 MB, 2024); `landcover --bbox` devuelve CORINE; tests de contrato verdes
sin red; README ampliado; nada de descargas automáticas.

---

## v1.0 — Toolkit geoespacial para agentes (4-6 semanas · 80-120 h)

| Área | Funcionalidad | Notas |
|---|---|---|
| MCP | `ign mcp` por stdio (extra `[mcp]`, SDK oficial) con una herramienta por comando; read-only; `--list-tools` | PR separada; ~600-900 líneas con tests |
| Port TypeScript para Reforma Digital | `packages/ign` con la capa de servicios y `/mcp/ign` en la web, si los mantenedores lo piden | 2-3 días; solo si se acuerda |
| Operaciones batch | `--stdin` NDJSON, `--concurrency N` con límite, reanudación de descargas por `--resume` | Cuidado con cortesía |
| Procesamiento | `dem` con estadísticas por bbox con `[raster]`; `lidar clip` local con `[lidar]` (laspy) tras descarga manual del LAZ | El recorte remoto de LAZ no existe |
| Búsqueda unificada | `ign search "pnoa lidar"` que cruce catálogo CNIG + CSW + colecciones OGC | Necesita CSW IDEE y catálogo |
| Evolución de contrato | `--crs` extendido, `--format geojson`, `--schema` para JSON Schema de salida | — |
| Distribución | Homebrew tap, Scoop, Docker arm64; docs en sitio (GitHub Pages/MkDocs) | Opcional |
| Observabilidad de deriva | `live-smoke` semanal con issue automática; fixtures con fecha y aviso | Mantenimiento barato |

**Criterios de aceptación v1.0:** `ign mcp` listado y probado contra un cliente MCP real (Claude Code
o Codex), 100% read-only; suite con >85% de cobertura; `ign --schema` documentado; un agente sin acceso
a la red de documentación resuelve las tareas del benchmark (elevación, perfil, límites, ortofoto
histórica, terremotos) solo con `ign --help`; costes 0 €.

---

## Resumen de esfuerzo y secuencia

| Entrega | Horas | PRs | Cada PR |
|---|---|---|---|
| v0.1 | 50-75 h | 1 (o 2: CLI y README/ejemplos) | ≤1.500 líneas |
| v0.2 | 20-30 h | 1 | ≤1.200 líneas |
| v1.0 | 80-120 h | 2-3 (MCP, batch/proc, TS opcional) | ≤1.500 líneas |
| **Total** | **150-225 h** | | |

**Orden si hay prisa por contribuir:** v0.1 sin `dem`, `ortho` ni `quakes` (5 comandos, 35-50 h) →
PR a Reforma Digital → `dem`, `ortho`, `quakes` → v0.2 → MCP. Eso da una primera contribución en 1-2
semanas y el resto según la acogida.
