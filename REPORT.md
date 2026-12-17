# ign-cli — Informe de viabilidad

**Fecha:** 2026-12-17 · **Autor:** investigación para Germán Padua · **Recomendación: CONDITIONAL GO**

Investiga si conviene construir `ign-cli`: una CLI open source (y MCP opcional) para que agentes de IA
accedan a los servicios y datos del IGN, CNIG e IDEE, como contribución a
[Reforma Digital](https://github.com/samuelcorsan/reforma-digital) y su iniciativa CLIverso.

Todo lo que sigue se apoya en peticiones reales hechas el 2026-12-17 desde el servidor de trabajo
(`User-Agent: ign-cli-research/0.1 (probe)`), en el repo de Reforma Digital (clon `f815adf`) y en las
APIs públicas de GitHub/PyPI/npm. Lo no verificado va marcado como tal.

**Documentos hermanos:**

| Documento | Contenido |
|---|---|
| [`REFORMA_DIGITAL.md`](REFORMA_DIGITAL.md) | Arquitectura, catálogo de CLIs/MCP, convenciones y proceso de contribución |
| [`API_INVENTORY.md`](API_INVENTORY.md) + [`api_inventory.json`](api_inventory.json) | 80 servicios catalogados (64 VERIFIED) y datos estructurados |
| [`VERIFICATION.md`](VERIFICATION.md) | Los 13 casos mínimos con URL, HTTP, tiempo, tamaño y muestras |
| [`COMPETITIVE_ANALYSIS.md`](COMPETITIVE_ANALYSIS.md) | Qué existe ya, solapes, librerías y riesgo |
| [`LICENCIAS.md`](LICENCIAS.md) | CC BY 4.0, atribución literal, Catastro, costes y sostenibilidad |
| [`CLI_SPEC.md`](CLI_SPEC.md) | Especificación de comandos, salidas, errores y códigos de salida |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Arquitectura técnica, dependencias, pruebas, CI y MCP |
| [`ROADMAP.md`](ROADMAP.md) | v0.1, v0.2, v1.0 con esfuerzo, riesgos y criterios de aceptación |
| [`IMPLEMENTATION_PROMPT.md`](IMPLEMENTATION_PROMPT.md) | Prompt autocontenido para implementar el MVP |
| `probes/` · `samples/` | 42 scripts reproducibles y muestras pequeñas de respuestas |

---

## 1. Respuesta corta

**¿Tiene sentido desarrollar `ign-cli`?** Sí, con condiciones. No porque falte una API —el IGN
publica varias y todas responden—, sino porque hoy un agente tiene que descubrir y concatenar **más
de siete hosts, cinco protocolos y tres formatos** para hacer cosas básicas como "dame la altitud de
este punto", "qué ortofoto había aquí en 2020" o "qué tesela LiDAR cubre este bbox". No existe ningún
CLI ni MCP que una IGN + CNIG + IDEE + PNOA con salida uniforme y atribución por respuesta. El único
CLI español encontrado (`trece`, CartoCiudad, Apache-2.0, 4★) está en alpha `0.0.0a1` y sin commits
desde mayo de 2025. El equivalente internacional más maduro es francés: `ignfab/geocontext`, MCP MIT
del propio IGN galo, 36★ y 23 commits en 90 días.

**¿Qué aportaría respecto a lo existente?** Un único binario sin cuenta ni claves que: (1) resuelve
elevación, perfiles, límites, topónimos, geocodificación, ortofotos (actuales e históricas), mapas por
bbox, MDT/MDS por bbox y terremotos con una sola invocación; (2) devuelve **JSON/GeoJSON normalizado,
estable y versionado** (hoy hay GML, JSON-FG, HTML y XML según el servicio); (3) lleva **atribución
obligatoria** en cada respuesta (CC BY 4.0, forma literal exigida); (4) localiza **teselas LiDAR PNOA**
por bbox (nadie lo hace hoy); (5) expone el mismo núcleo como **`ign mcp`** en stdio; y (6) es honesto
con lo que no puede: la descarga binaria del Centro de Descargas exige reCAPTCHA y no se automatiza.

**¿Cuáles son las cinco funcionalidades más interesantes para el MVP?**

1. **`elevation`** — altitud de uno o muchos puntos (WKT, ~1,6 s, 17,26 m en Almería).
2. **`profile`** — perfil de elevación entre dos puntos (Sierra Nevada, 52 puntos en ~1,5 s).
3. **`bounds`** — límites administrativos por nombre y nivel (Almería provincia y municipio).
4. **`map` / `ortho`** — imagen de un bbox: mapa base, ortofoto actual y ortofoto histórica por año.
5. **`search`** — búsqueda de lugar: topónimo (Nomenclátor) o geocodificación (CartoCiudad).

`transform`, `quakes` y `dem` (MDT/MDS por WCS) son coste casi nulo y entran en v0.1 como utilidades.

**¿Qué APIs utilizarías exactamente?**

| Comando | API | Endpoint |
|---|---|---|
| elevation, profile, transform, stats | OGC API Processes (IDEE) | `POST https://api-processes.idee.es/processes/{getElevation,elevationProfile,coordinatesTransform,simplifiedStatistics}/execution` |
| bounds, toponym | OGC API Features (IGN) | `GET https://api-features.ign.es/collections/{administrativeunit,administrativeboundary,namedplace}/items` |
| geocode | CartoCiudad (IGN/CNIG) | `GET https://www.cartociudad.es/geocoder/api/geocoder/{find,candidates,reverseGeocode}` |
| map, ortho | WMS/WMTS IGN (+ OGC API Maps) | `https://www.ign.es/wms-inspire/ign-base`, `https://www.ign.es/wms-inspire/pnoa-ma`, `https://www.ign.es/wms/pnoa-historico` |
| dem | WCS IDEE | `https://servicios.idee.es/wcs-inspire/mdt`, `https://wcs-mds.idee.es/mds` |
| quakes | GeoRSS sismología (IGN) | `https://www.ign.es/ign/RssTools/sismologia.xml` |
| landcover | WFS/API Features IDEE | `https://servicios.idee.es/wfs-inspire/ocupacion-suelo`, `https://api-features.idee.es/collections/landcoverunit` |
| lidar locate | Centro de Descargas (CNIG) | `POST https://centrodedescargas.cnig.es/CentroDescargas/archivosSerie` (HTML) |
| datasets | Catálogo CNIG + ATOM + CSW | `https://centrodedescargas.cnig.es/...`, `https://www.ign.es/atom/ds.es.xml` |

**¿Cuáles he probado realmente?** Las 13 pruebas mínimas, con sus peticiones y respuestas: **11
VERIFIED, 1 PARTIAL, 1 UNAVAILABLE** (`VERIFICATION.md`). Además, sondeo y catálogo de 80 servicios:
**64 VERIFIED, 7 PARTIAL, 7 DOCUMENTED, 2 BLOCKED** (`API_INVENTORY.md`).

**¿Qué dificultades técnicas anticipo?**

1. **`api-processes` es quisquilloso y falla en silencio**: solo WKT (GeoJSON da HTTP 200 con
   `InvalidParameterValue`), `elevationProfile` exige `MULTIPOINT` (no `LINESTRING`),
   `coordinatesTransform` solo acepta un `[x,y]` plano por petición, y fuera de cobertura devuelve
   `-9999`. Cualquier petición mal formada llega con HTTP 200.
2. **Los errores viajan dentro de HTTP 200** también en WMS (ancho >4096 px devuelve XML de error
   con código 200) y las ortofotos históricas sin datos pesan 379 B. Un CLI para agentes **tiene que
   validar el cuerpo**, no el código.
3. **Geometrías enormes**: `administrativeunit?nameunit=Almería` son 3,76 MB; `limit=10000` devolvió
   1,19 GB. Hay que paginar y, por defecto, no imprimir geometría.
4. **El Centro de Descargas no es una API**: listados por POST de formulario (HTML, 20 filas por
   página) y descarga con reCAPTCHA v3 + firma en cliente; `initDescargaDir` dio 403. **No se puede
   prometer descarga desatendida** de LAZ/ortofotos/SIOSE.
5. **No existe nube de puntos recortable por bbox**. La unidad mínima es la tesela LAZ de 1×1 km (69 MB
   en el ejemplo de Madrid) y ninguna API/cobertura ofrece LiDAR. Lo que sí se recorta por bbox es el
   **ráster derivado** (MDT/MDS) vía WCS.
6. **Ortofotos históricas**: el WMS siempre responde 200; hay que distinguir años con datos de años
   sin cobertura mirando el tamaño/imagen.
7. **Límites de tamaño de salida**: WMS y WCS 4096 px; API-Maps falla a 5000; API-Coverages devuelve
   500 con bbox (no usar).
8. **Documentación engañosa o inexistente**: el *manual* de descarga automática del CNIG es una app
   Java Web Start (`.jnlp`); varios endpoints de la memoria del equipo estaban mal (`www.ign.es/wms-inspire/mdt`
   y `.../wfs-inspire/redes-geodesicas` dan 404; los buenos son `servicios.idee.es/...` y `www.ign.es/wfs`).

**¿Qué funcionalidades descartarías inicialmente?** Mercado: descarga desatendida del Centro de
Descargas (BLOCKED), LiDAR recortado por bbox (UNAVAILABLE), nubes de puntos en general, modelos 3D de
ciudad, fotogrametría (bsq-fotogramas es lento y de nicho), volcanes, radiación solar, rutas del Camino
de Santiago, geodesia (redes ERGNSS/REDNAP/ROI: datos públicos pero de nicho muy alto), hidrografía y
transporte vectorial (sí, pero segunda ronda), multimoneda… perdón, Catastro, datos de pago, cualquier
cosa con reCAPTCHA o scraping frágil.

**¿Cómo debería estructurarse el proyecto?** Python ≥3.11 con `click` + `httpx` + stdlib (≈ 0,7 MB, 8
paquetes). Un paquete `ign_cli` con `adapters/` (uno por servicio), `models/` (dataclasses + serialización JSON),
`commands/` (un módulo por comando), `cache/` (XDG, TTL), `mcp/` (`ign mcp` por stdio). Extras
opcionales `[geo]` (pyproj, shapely) y `[lidar]` (laspy[lazrs]). Nada pesado en el núcleo: geopandas
71,8 MB, rasterio 53,5 MB, gdal y pdal ni se instalan aquí. Tests con vitest-like `CliRunner` + respx,
fixtures reales recortados, marcador `live` con variable de entorno. CI en GitHub Actions (3.11-3.13),
publicación en PyPI con Trusted Publishing, `uvx`/`pipx` y `uv tool install`. Licencia MIT. El MCP se
construye sobre la misma capa de servicios, de solo lectura, y se puede portar a TypeScript para la
web de Reforma Digital (`packages/ign`) si los mantenedores lo piden.

**¿Qué esfuerzo supondría una primera versión?** v0.1 entre 50 y 75 horas de trabajo humano (o 2-3
sesiones largas de agente con revisión). Son ~1.200-1.800 líneas de código de producción y ~1.500 de
pruebas, con 7 comandos: `elevation`, `profile`, `transform`, `bounds`, `toponym`, `geocode`, `map`
(+`ortho` y `quakes` si se llega). Calendario realista: 2-3 semanas a tiempo parcial. v0.2 añade
`dem`, `ortho --year`, `lidar locate`, `landcover`, `search` de datasets: +4-6 días. v1.0 (batch, MCP,
contra-reloj, caché, `--dry-run` completo) es un proyecto de 4-6 semanas en total.

**¿Cómo podría convertirse en una contribución relevante para Reforma Digital?** Hay tres piezas
que encajan con lo que existe y una conflicto que hay que cerrar antes de escribir código:

- Reforma Digital ya tiene un **MCP de Catastro** (`packages/mcp/src/catastro.ts`, PR #260 fusionada) y
  una **PR abierta** con un MCP de CartoCiudad (PR #313, AzuelZero, CI verde, `mergeable: BEHIND`).
  Si `ign-cli` incluye `geocode`, **hay que coordinar con esa PR o absorberla**: no abrir otra pieza
  que haga lo mismo. La decisión natural: `ign-cli` como CLI upstream propio (o repositorio nuevo) y,
  si se publica en la web, un `packages/ign` en TypeScript para `/mcp/ign`; el solape con CartoCiudad se
  resuelve manteniendo la PR #313 o cerrando su servidor en favor del nuestro, no las dos cosas.
- Toda CLI de `clis/` es hoy un **submódulo de terceros** con su `upstream/`. `ign-cli` no tiene
  upstream: hay que preguntar a los mantenedores si admiten una CLI propia bajo `clis/ign/` (con
  README y submódulo a nuestro repo) o si prefieren que viva como `packages/ign` + MCP y se publique
  aparte. Es la primera pregunta, y conviene pactarla antes que la arquitectura.
- Encaja en su convención: licencia MIT, JSON en cada orden, códigos de salida estables (0/2/3/5/7
  como renfe-cli y vinted-cli), orden `mcp` (vía preferida), pruebas sin red, PR de <~1.500 líneas
  para que quepa la revisión (por eso la división CLI → MCP en dos PRs), y atribución obligatoria.

---

## 2. Reforma Digital en 30 segundos

Monorepo **pnpm** (Node ≥22.18, ESM, TypeScript 7, turbo, vitest, oxlint, prettier, knip) con 4 apps
(web Next.js 16, extensión Chrome MV3, playground, ingestion en Python), 14 paquetes, 4 sites y 6 clis.
`pnpm check` corre lint, workspaces, knip, typecheck, test, build y auditoría de bundle. `clis/` está
**fuera** de pnpm, oxlint, prettier y knip: cada CLI es un submódulo git (`clis/<n>/upstream/`) +
`README.md`, una por fuente. No hay CLI ni MCP del IGN en `main`; el único MCP adyacente es Catastro
(en `packages/mcp`), y CartoCiudad está en la PR #313. Los mantenedores son el cuello de botella: 7
PRs de CLI abiertas y ~20 de MCP. Detalle completo, con pines de cada submódulo y las tres CLIs de
referencia (renfe-cli, alsa-cli, vinted-cli), en [`REFORMA_DIGITAL.md`](REFORMA_DIGITAL.md).

---

## 3. Servicios disponibles (resumen)

El inventario completo (80 servicios, 64 VERIFIED) está en [`API_INVENTORY.md`](API_INVENTORY.md);
estos son los grupos que importan para el CLI:

| Grupo | Qué hay | Estado |
|---|---|---|
| Elevación y procesos | `api-processes.idee.es`: 11 procesos (altitud, perfil, estadísticas, transformación, unidades, radiación solar, entidad cercana, fotogramas…) | VERIFIED, JSON, síncrono, sin clave |
| Features IGN | `api-features.ign.es`: 11 colecciones (límites, unidades administrativas, nomenclátor, núcleos, redes geodésicas) | VERIFIED, GeoJSON, paginación `offset` |
| Features IDEE | `api-features.idee.es`: 38 colecciones (direcciones, cobertura del suelo, hidrografía, transporte…) | VERIFIED |
| Mapas | `api-maps.ign.es` (2), `api-maps.idee.es` (10) | VERIFIED (PNG; falla a 5000 px) |
| WMS/WMTS/WFS/WCS | PNOA actual e histórico (42 capas), ign-base, MDT/MDS (WCS), CORINE, Nomenclátor, límites… | VERIFIED |
| Coberturas OGC | `api-coverages.idee.es`: 26 coberturas | PARTIAL: catálogo OK, GetCoverage con bbox da 500 → usar WCS |
| Centro de Descargas | Catálogo y listado de ficheros de series (LiDAR, MDT, ortofotos, SIOSE, CORINE) | VERIFIED listar; **descarga BLOCKED (reCAPTCHA)** |
| Geocodificación | CartoCiudad REST (`find`, `candidates`, `reverseGeocode`) | VERIFIED |
| Sismología | GeoRSS `sismologia.xml` (últimos 10 días) | VERIFIED |
| Catálogos | ATOM `ds.es.xml`, CSW IDEE (GetRecords/GetRecordById); CSW IGN (520) | PARTIAL |
| ArcGIS REST | `serviciosgis2.ign.es` (terremotos históricos, SIOSE, CORINE, poblaciones), `certiserviciosgis.ign.es` | VERIFIED (descubiertos) |

---

## 4. Pruebas empíricas (resumen)

Las 13 pruebas con su URL exacta y su muestra están en [`VERIFICATION.md`](VERIFICATION.md) y en
`samples/case01_results.json` … `case13_results.json`.

| # | Caso (Almería / Madrid / Sierra Nevada) | Resultado | Clave |
|---|---|---|---|
| 1 | Elevación en Almería | VERIFIED | `getElevation` WKT → 17,261 m; `-9999` = fuera de cobertura |
| 2 | Perfil Sierra Nevada (~5 km) | VERIFIED | `MULTIPOINT` WKT, `distance=100` → 52 puntos |
| 3 | Límites de Almería | VERIFIED | `administrativeunit?nameunit=Almería` = 2 features, 3,76 MB |
| 4 | Buscar entidad por nombre | VERIFIED | CartoCiudad `find` y `namedplace?etiqueta=`; `q=` se ignora |
| 5 | 4326 → 25830 | VERIFIED | `[x,y]` plano, 55 ms; lotes hay que iterarlos |
| 6 | Ortofoto de Madrid | VERIFIED | WMS 512 px 84 KB en 27 ms; WMTS/XYZ idénticos |
| 7 | Ortofotos históricas de Madrid | VERIFIED | 42 capas; 2006..2023 con datos, otras 379 B (vacías) |
| 8 | Muestra de MDT | VERIFIED | WCS `GetCoverage` 200×200 m → TIFF 584 B en 62 ms |
| 9 | Localizar LiDAR | PARTIAL | listado HTML 20 filas/página; `initDescargaDir` 403 |
| 10 | LiDAR recortado por bbox | UNAVAILABLE | no existe; sí MDS/MDT recortado por WCS |
| 11 | Terremotos recientes | VERIFIED | GeoRSS 14 eventos en 30 ms |
| 12 | Usos del suelo | VERIFIED | CORINE por WFS/API Features; SIOSE solo empaquetado |
| 13 | Mapa por bbox | VERIFIED | WMS ign-base 1024×768 → 623 KB en 39 ms |

---

## 5. Matriz de priorización (1–10)

Criterios: **U** utilidad para agentes · **V** viabilidad técnica (probada) · **D** diferenciación frente
a lo existente · **F** facilidad de implementación · **R** fiabilidad de la fuente · **M** bajo coste de
mantenimiento (10 = trivial, 1 = frágil). Media simple.

| Funcionalidad | U | V | D | F | R | M | Media |
|---|---|---|---|---|---|---|---|
| Elevación de punto(s) | 10 | 10 | 7 | 10 | 9 | 9 | **9,2** |
| Perfil de elevación | 8 | 9 | 7 | 9 | 8 | 8 | **8,2** |
| Transformación de coordenadas | 8 | 10 | 5 | 10 | 9 | 9 | **8,5** |
| Límites administrativos | 9 | 9 | 6 | 8 | 9 | 9 | **8,3** |
| Nomenclátor (topónimos) | 8 | 9 | 6 | 9 | 8 | 9 | **8,2** |
| Geocodificación CartoCiudad | 10 | 10 | 4 | 9 | 8 | 7 | **8,0** |
| Mapa base por bbox | 9 | 10 | 5 | 9 | 9 | 9 | **8,5** |
| Ortofoto actual | 9 | 10 | 6 | 8 | 9 | 8 | **8,3** |
| Ortofotos históricas | 8 | 9 | 8 | 7 | 8 | 7 | **7,8** |
| MDT/MDS por bbox (WCS) | 9 | 9 | 7 | 8 | 8 | 8 | **8,2** |
| LiDAR: localizar teselas | 9 | 7 | 9 | 6 | 6 | 5 | **6,8** |
| LiDAR: descarga/recorte | 10 | 2 | 9 | 3 | 4 | 4 | **5,3** |
| Terremotos | 7 | 10 | 6 | 10 | 8 | 8 | **8,2** |
| Usos del suelo (CORINE) | 7 | 9 | 6 | 8 | 8 | 8 | **7,7** |
| Descubrimiento de datasets | 7 | 6 | 6 | 6 | 6 | 6 | **6,2** |
| Geodesia (redes) | 5 | 9 | 6 | 9 | 8 | 9 | **7,7** |
| Hidrografía / transporte | 6 | 9 | 6 | 8 | 8 | 8 | **7,5** |
| Radiación solar | 5 | 8 | 7 | 8 | 7 | 8 | **7,2** |

**Lectura:** el núcleo barato y fiable (elevación, transformación, límites, nomenclátor, mapa, MDT)
saca medias de 8,2-9,2. LiDAR destaca en diferenciación pero su descarga es la única que rompe
viabilidad. Ganan las funcionalidades con **una petición, JSON y sin clave**.

---

## 6. Licencias y sostenibilidad (lo esencial)

- **Datos del IGN/CNIG: CC BY 4.0** (Orden FOM/2807/2015; confirmado en la licencia oficial y en las
  `GetCapabilities`, que declaran `AccessConstraints: CC BY 4.0 scne.es`). Se exige atribución literal
  y fecha. Las fórmulas exactas por producto se obtuvieron de la API pública de SCNE
  (`getReconocimiento.php`) y están en [`LICENCIAS.md`](LICENCIAS.md) §2.2: p. ej. PNOA,
  LiDAR-PNOA-cob3, MDT25, MDS05, SIOSE, CLC y CartoCiudad tienen cada una la suya. **Cada respuesta del
  CLI debe llevar su atribución**.
- **Catastro no es CC BY 4.0**: los datos originales no se redistribuyen y las obras derivadas exigen
  cita a la DGC y fecha. Ya hay MCP de Catastro en Reforma Digital; fuera del alcance del MVP.
- **Código: MIT** (coherente con Reforma Digital y con las 6 CLIs existentes).
- **Costes recurrentes: 0 €** — repo público en GitHub, Actions gratuitas en repos públicos, PyPI con
  Trusted Publishing, npm. `ign-cli` estaba libre en PyPI y npm el 2026-12-17 (`ign` está cogido).
- **No automatizar el Centro de Descargas** (reCAPTCHA + detección de WebDriver). El CLI puede listar
  y abrir el navegador del usuario, pero no descargar solo. Los tests no deben depender de servicios
  vivos (fixtures) y los `live` van tras `IGN_CLI_LIVE=1`.
- **Deriva de endpoints**: en esta investigación aparecieron dos 404 por rutas asumidas. Mitigación:
  tests de contrato con grabaciones, fecha de comprobación visible en `--provenance`, adaptadores
  aislados por servicio y un job semanal que marque deriva.

---

## 7. Recomendación

### CONDITIONAL GO

**Go** porque el hueco es real y el núcleo funciona hoy: 11 de 13 casos en una sola petición, sin
cuenta ni clave, sin dependencias geoespaciales pesadas, con 0 € de coste. La diferenciación es clara
(ningún CLI ni MCP une IGN+CNIG+IDEE+PNOA, y nadie hace LiDAR por bbox). Y encaja con Reforma Digital
en licencia, estilo y necesidad.

**Condiciones (se cierran antes de escribir código):**

1. **Acordar con los mantenedores de Reforma Digital** el encaje: primera CLI sin upstream (`clis/ign/`
   con README + submódulo a nuestro repo) o `packages/ign` + MCP. Aclarar el solape con la PR #313
   (CartoCiudad): o la mantenemos, o nuestro `geocode` la sustituye, pero no dos servidores iguales.
2. **Acreditar la primera entrega como PR de ≤1.500 líneas**: v0.1 = CLI en Python (mit), sin MCP;
   MCP después (en `ign-cli` como `ign mcp` y, si toca, port TS para la web).
3. **No prometer** descarga desatendida del CNIG ni LiDAR recortado: el README debe decir BLOCKED /
   UNAVAILABLE con la evidencia.
4. **Atribución obligatoria** en cada respuesta y `--provenance` con fecha de consulta.
5. **Nombre y registro**: `ign-cli` libre en PyPI/npm, aviso de "no oficial" en el README.

**Si no se cierra la condición 1** (Reforma Digital no admite CLI propia o el solape con CartoCiudad
no se resuelve), sigue teniendo sentido como proyecto propio (repositorio `ign-cli` MIT, PyPI) y como
CLI local; pero la contribución a Reforma Digital quedaría en `packages/ign`, más costosa (TypeScript).

---

## 8. Fuentes y reproducibilidad

Todas las pruebas se repiten con `bash probes/00_orquestador_pruebas_iniciales.sh` y los scripts de
`probes/` (requieren Python 3 + `requests`; ver cabecera de cada uno). Las respuestas crudas están en
`samples/` (texto recortado <50 KB; binarios solo con metadatos). Fecha de ejecución: 2026-12-17 UTC.
Fuentes externas citadas en cada documento hermano (GitHub API, PyPI, npm, BOE, IGN, SCNE, Reforma
Digital).
