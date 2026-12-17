# Análisis competitivo de `ign-cli`

**Fecha de trabajo:** 2026-12-15
**Mediciones:** consultas a GitHub REST API, PyPI JSON API, registry de npm, `pip --dry-run` y sondeos HTTP ejecutados el **2026-12-17 (UTC)** desde el servidor de trabajo. Se indica la fecha real porque las cifras de estrellas, commits y versiones son de ese día.
**Objeto:** viabilidad de un CLI open source (y MCP opcional) para IGN/CNIG: qué hay ya, con quién se solapa, qué librerías merecen la pena y qué hueco real queda.

Clasificación usada (según `docs/CONTEXTO.md`): `VERIFIED` (comprobado con respuesta HTTP y código), `PARTIAL` (comprobado en parte), `DOCUMENTED` (solo documentación), `BLOCKED` (inaccesible desde este entorno), `UNAVAILABLE` (no existe).

---

## 0. Resumen ejecutivo

- **La combinación IGN/CNIG completo no está cubierta por nadie.** Hay piezas sueltas: un CLI de una sola fuente (`trece`, CartoCiudad, alpha, sin mantenimiento), un MCP de consulta cartográfica y geología (`IGN-IGME-MCP`, alta 2026-09-01 y último push 2026-09-02, 0★), un MCP alojado sobre `api-features.ign.es` sin repositorio localizable, y una app web de descarga de MDT (`ign-dem-grabber`, GPL-3.0, parada desde 2024-12).
- **Nadie ofrece LiDAR PNOA por bbox.** Ni CLI, ni MCP, ni librería Python publicada y mantenida. Lo más cercano son apps de escritorio/web (`Mapa_LIDAR`, 0★) y un plugin de QGIS de procesado (`SilviLiDAR`). El IGN sí publica MDT como *coverages* OGC API (26 colecciones, `api-coverages.idee.es`) y el Mapa LiDAR como WMS ráster, pero **no nubes de puntos**.
- **El propio CNIG no tiene CLI ni API de descarga masiva**: su "descarga automática" oficial es una aplicación Java Web Start (`.jnlp`) — verificado en `ManualDescargaAutomatica.pdf`. El catálogo del Centro de Descargas es HTML de ~237 KB con AJAX interno no documentado (`archivosSerie`, `descargaDirS3`), por lo que `trece` recurre a un navegador headless (Playwright).
- **El equivalente internacional más maduro es francés**: `ignfab/geocontext` (MCP de la Géoplateforme, 36★, MIT, 23 commits en 90 días, 554 descargas npm/mes), mantenido dentro de la fábrica del IGN francés. Es el modelo a seguir (y el riesgo de "que lo haga el propio IGN").
- **Stack mínimo útil para el MVP: 8 paquetes y ~0,7 MB** (`click` + `httpx` + stdlib). No hace falta nada geoespacial pesado: `geopandas` mide aquí **71,8 MB / 10 paquetes** y `rasterio` **53,5 MB / 7 paquetes**; `gdal` y `pdal` ni siquiera son instalables solo con pip (requieren librería C++ del sistema; en esta máquina no están: `gdalinfo`/`pdal` ausentes, `import osgeo` falla).
- **Riesgo principal:** solapamiento parcial con `IGN-IGME-MCP` y con el MCP hosted de MCPStamp sobre `api-features`, ambos de bajo mantenimiento; y fragilidad técnica por depender de endpoints internos del Centro de Descargas. Licencias: casi todo lo reutilizable interesante es GPL-3.0/EUPL-1.2; lo compatible con MIT (Reforma Digital) es `geocontext`, `swisstopo-mcp`, `PyCiudad`, `Mapa_LIDAR`, `IGN-IGME-MCP` (MIT según README).

---

## 1. ¿Está cubierta ya la combinación IGN/CNIG?

**Respuesta corta: no.** Existe cobertura *por capas*, nunca integrada y nunca con LiDAR descargable. Tabla de solapamiento:

| Capa funcional | ¿Cubierta? | Por quién (URL) | ★ | Último commit | Licencia | Veredicto |
|---|---|---|---|---|---|---|
| Descarga CartoCiudad por provincia | Sí (única fuente) | [ernestofgonzalez/trece](https://github.com/ernestofgonzalez/trece) · [PyPI](https://pypi.org/project/trece/) | 4 | 2025-05-23 | Apache-2.0 | **Parcial**: alpha `0.0.0a1`, 0 commits en 90 días, solo CartoCiudad, scraping con Playwright |
| Descarga MDT/MDE (ráster) | Sí (web) | [martgnz/ign-dem-grabber](https://github.com/martgnz/ign-dem-grabber) | 17 | 2024-12-30 | GPL-3.0 | **Parcial**: app SvelteKit, no CLI, sin releases, parada |
| Descarga/organización bloques LiDAR | Solo visor local | [MiCalvo/Mapa_LIDAR](https://github.com/MiCalvo/Mapa_LIDAR) | 0 | 2026-09-23 | MIT | **Parcial**: descarga automática solo CyL/geoEuskadi; resto enlaza al CNIG; v0.4 experimental |
| Procesado LiDAR PNOA (forestal) | Sí (QGIS) | [silvilidar/SilviLiDAR](https://github.com/silvilidar/SilviLiDAR) | 12 | 2026-02-13 | GPL-3.0 | **Sí, pero otro problema**: requiere FUSION/LAStools en Windows |
| Procesado LiDAR PNOA (MDT) | Sí (librería) | [cartolid/cartolidar](https://github.com/cartolid/cartolidar) · [PyPI](https://pypi.org/project/cartolidar/) | 0 | 2024-01-16 | GPL-3.0 | **Sí, pero abandonado**: PyPI `0.0a14` de 2022-07-20, `numba==0.53.0` |
| Geocodificación CartoCiudad | Sí (librería) | [PedroOrtix/PyCiudad](https://github.com/PedroOrtix/PyCiudad) · [PyLadiesMadrid/pycartociudad](https://github.com/PyLadiesMadrid/pycartociudad) | 1 / 4 | 2025-06-28 / 2020-12-19 | MIT / GPL-3.0 | **Sí, pero sin publicar/muertas**: `PyCiudad` da 404 en PyPI; `pycartociudad` es de 2020 |
| MCP de consulta IGN (OGC + ArcGIS) | Sí (MCP) | [davidcervigonluna/IGN-IGME-MCP](https://github.com/davidcervigonluna/IGN-IGME-MCP) | 0 | 2026-09-02 | MIT según README (API: NOASSERTION) | **Parcial**: 5 perfiles / 113 herramientas, solo lectura, compone mapas; sin descargas, sin LiDAR, sin geocodificador |
| MCP sobre OGC API Features del IGN | Sí (alojado, sin repo) | [Glama: theluckystrike/spain-cnig-ign-geospatial-ogc-mcp](https://glama.ai/mcp/servers/theluckystrike/spain-cnig-ign-geospatial-ogc-mcp) | — | — | — | **Parcial**: 5 herramientas sobre `api-features.ign.es`, Worker de Cloudflare; repositorio no localizado en GitHub |
| MCP de Catastro (adyacente) | Muy cubierto | [CabhuDev/mcp_Catastro](https://github.com/CabhuDev/mcp_Catastro) y ≥ 7 más | 7 máx. | 2026-10-17 | MIT | **Saturado, y no es IGN** (Dirección General del Catastro) |
| MCP de LiDAR / PNOA / IDEE / Iberpix | **No** | — | — | — | — | **UNAVAILABLE**: 0 resultados para `mcp pnoa`, `mcp cnig`, `mcp iberpix`, `mcp geoeuskadi` |
| CLI oficial del IGN/CNIG | **No** | Único CLI oficial: [`api-cnig-create-plugin`](https://www.npmjs.com/package/api-cnig-create-plugin) (npm, 69 descargas/mes) | — | 2024-10-14 | EUPL | **No existe** CLI de datos. La org [IGN-CNIG](https://github.com/orgs/IGN-CNIG/repositories) tiene 5 repos, ninguno de consulta/descarga |

**Conclusión (a):** ningún proyecto une IGN + CNIG + IDEE + PNOA en un único CLI con JSON normalizado; el único CLI español encontrado cubre un producto (CartoCiudad) y está en alpha sin actividad. El hueco es real **a fecha 2026-12-15**.

---

## 2. Panorama de herramientas relevantes

Tabla ordenada por relevancia para `ign-cli`. Todas las cifras: GitHub API 2026-12-17; "commits 90d" = commits desde 2026-09-18.

| # | Herramienta | País | Tipo | Qué hace | Licencia | Último commit | Commits 90d | ★ |
|---|---|---|---|---|---|---|---|---|
| 1 | [ignfab/geocontext](https://github.com/ignfab/geocontext) | FR | MCP (TS, npm) | Geocodifica, altitud, distancia, ADMIN-EXPRESS, cadastre, urbanisme, capas WFS de la Géoplateforme | MIT | 2026-12-15 | 23 | 36 |
| 2 | [ernestofgonzalez/trece](https://github.com/ernestofgonzalez/trece) | ES | CLI (Python) | Descarga GeoPackage de CartoCiudad por provincia | Apache-2.0 | 2025-05-23 | 0 | 4 |
| 3 | [davidcervigonluna/IGN-IGME-MCP](https://github.com/davidcervigonluna/IGN-IGME-MCP) | ES | MCP (Python) | Consulta IGN (WMS/WMTS/WFS) + IGME (ArcGIS REST), compone mapas con leyenda y escala | MIT (README) | 2026-09-02 | 0 | 0 |
| 4 | [martgnz/ign-dem-grabber](https://github.com/martgnz/ign-dem-grabber) | ES | Web app (SvelteKit) | Descarga MDT del Centro de Descargas | GPL-3.0 | 2024-12-30 | 0 | 17 |
| 5 | [MiCalvo/Mapa_LIDAR](https://github.com/MiCalvo/Mapa_LIDAR) | ES | App local (JS+Python) | Selecciona bloques PNOA-LiDAR 2×2 km, descarga y muestra 3D | MIT | 2026-09-23 | 3 | 0 |
| 6 | [CabhuDev/mcp_Catastro](https://github.com/CabhuDev/mcp_Catastro) | ES | MCP (Python) | Consultas Catastro (parcelas, coordenadas, división horizontal) | MIT | 2026-10-17 | 1 | 7 |
| 7 | [silvilidar/SilviLiDAR](https://github.com/silvilidar/SilviLiDAR) | ES | Plugin QGIS | Procesa LAZ/LAS PNOA → estratos forestales con FUSION | GPL-3.0 | 2026-02-13 | 0 | 12 |
| 8 | [malkreide/swisstopo-mcp](https://github.com/malkreide/swisstopo-mcp) | CH | MCP (Python) | 20 herramientas (la descripción del repo dice 13): geocoding, altitud, STAC, WMTS, ÖREB, sin auth | MIT | 2026-11-22 | 35 | 12 |
| 9 | [DHersh3094/USGS-LiDAR-CLI-Tool](https://github.com/DHersh3094/USGS-LiDAR-CLI-Tool) | US | CLI (Python) | Descarga LiDAR 3DEP por GeoJSON; dry-run; requiere PDAL | GPL-3.0 | 2025-05-25 | 0 | 10 |
| 10 | [paul-carteron/happign](https://github.com/paul-carteron/happign) | FR | Librería R (CRAN) | WFS, API Carto y WMS del IGN francés | GPL-3.0 | 2026-02-25 | 0 | 39 |
| 11 | [cusicand/lidarhd_ign_downloader](https://github.com/cusicand/lidarhd_ign_downloader) | FR | Script Python | Descarga y remuestrea LiDAR HD del IGN | Apache-2.0 | 2026-04-16 | 0 | 24 |
| 12 | [philwilkes/ea_lidar](https://github.com/philwilkes/ea_lidar) | UK | Script CLI (Python) | Descarga masiva LiDAR de la Environment Agency por extent, año, resolución | MIT | 2025-03-24 | 0 | 7 |

Otras referencias internacionales (contexto, menos relevantes): `simonstoate/LidarDownloaderUK` (plugin QGIS, GPL-2.0, 2★, 2026-10-11); `zm8597/slovenian-lidar-data-downloader` (BSD-2, 1★, 2022); `InseeFrLab/pynsee` (93★, MIT, INSEE+IGN Francia, 2026-10-30); `Geoplateforme/sdk-entrepot` (2★, AGPL-3.0, SDK Python oficial del Entrepôt); `johvande/kadaster-open-data` (MCP PDOK, MIT, 1★); `hellosverre/kartverket-mcp` (Noruega, MIT, 1★); `JordanGunn/gdal-mcp` (87★, MIT); `jyou-syo/pointcloud-mcp` (LAS/LAZ por MCP, 2★, MIT, 2026-05-17); `sparkgeo/geo-mcp-servers` (lista curada, 279★, MIT, actualizada 2026-12-15).

### 2.1 Fichas de las cinco más cercanas

**ignfab/geocontext (Francia) — el equivalente funcional más maduro.**
MCP en TypeScript (npm `@ignfab/geocontext` v0.10.0, 554 descargas/mes), 36★, 8 forks, **55 issues/PR abiertas** (contador `open_issues_count` de GitHub), 23 commits en 90 días y release el mismo 2026-12-15. Herramientas declaradas en su README: `geocode`, `altitude`, `distance`, `adminexpress`, `cadastre`, `urbanisme`, `assiette_sup`, `gpf_search_types`, `gpf_describe_type`, `gpf_get_features`, `gpf_count_features`, `gpf_get_feature_by_id`, `gpf_get_features_layer`, `gpf_get_feature_by_id_layer`. Es un **prototipo en incubación en IGNfab** (así lo dice su sección "Statut et limites"), basado en un prototipo anterior archivado, con migración prevista a la org `IGNF` si se industrializa. No descarga ficheros ni toca LiDAR: consulta servicios en vivo.
*Lección para ign-cli:* demuestra que el patrón "un MCP que unifica los servicios del instituto geográfico, con respuestas filtradas para LLM y citando la fuente" es viable y tiene adopción; y que el propio IGN puede acabar ocupando ese espacio en España.

**ernestofgonzalez/trece (España) — el único CLI previo.**
CLI Click con un solo comando `trece download [--province] [-o]`. Descarga GeoPackage de CartoCiudad por provincia (2 capas: `portalpk_publi`, `manzana`). Implementación real (`trece/download.py`): **Playwright** contra `https://centrodedescargas.cnig.es/CentroDescargas/cartociudad`, navegando la tabla paginada del catálogo. Dependencias declaradas: `click`, `geopandas>=0.12.0`, `pandas>=1.5.0`, `playwright`. Publicado en PyPI como `0.0.0a1` (2025-05-23) y sin un solo commit posterior. 2 issues abiertas.  
*Límites:* una fuente, un formato, salida a disco sin JSON por stdout, sin códigos de salida documentados, dependencia de navegador headless, licencia Apache-2.0 (compatible). 
*Lección:* confirma que (1) el catálogo no tiene API limpia y (2) hay demanda; y que un CLI de scraping se abandona en cuanto cambia el HTML.

**davidcervigonluna/IGN-IGME-MCP (España) — el MCP más cercano.**
Python ≥3.11 con `uv`, 5 perfiles (`general`, `cartografia_ign`, `geologia`, `riesgos`, `agua`) con 19/25/27/21/21 herramientas (113 en total), respuestas siempre con servicio, editor, escala y fecha; 155 ficheros; `Dockerfile`, CI. Publicado el 2026-09-01 y último commit el 2026-09-02, 0★, sin releases ni issues públicas. **Sin dependencias geoespaciales pesadas**: habla HTTP contra `https://www.ign.es/wfs-inspire/unidades-administrativas`, `.../ngbe`, `https://www.ign.es/wms-inspire/pnoa-ma`, `https://www.ign.es/wmts/pnoa-ma`, `https://www.ign.es/wms-inspire/ignbase...` y ArcGIS REST de IGME; su comentario de perfil dice que el IGN publica "del orden de 25 WMS, 9 WMTS y 7 WFS".  
*Límites:* su sujeto es la geología (IGME) y su producto final son **imágenes** compuestas, no geometrías ni ficheros; no descarga, no geocodifica direcciones, no toca LiDAR; licencia de GitHub sin clasificar (NOASSERTION) aunque el README declara MIT.  
*Lección:* el patrón "perfiles de dominio + metadatos de procedencia" es el que un agente necesita; `ign-cli` se solaparía en consulta OGC pero lo complementaría en datos, LiDAR y salida estructurada.

**martgnz/ign-dem-grabber (España).**
App SvelteKit con scripts de datos que permite localizar y descargar MDT del Centro de Descargas; 17★, GPL-3.0, sin releases, último push 2024-12-30. El README remite a `centrodedescargas.cnig.es/CentroDescargas/modelos-digitales-elevaciones#MDTER`.  
*Límites:* solo ráster MDT; interfaz web (no scriptable); GPL-3.0; parada.

**MiCalvo/Mapa_LIDAR (España).**
Aplicación local (navegador + Python) que baja por niveles la rejilla UTM oficial de bloques LiDAR (100 km → 10 km → bloques 2×2 km), descarga automáticamente **solo donde hay enlace público directo (Castilla y León y geoEuskadi)** y para el resto da instrucciones y coordenadas para buscar en el Centro de Descargas; detecta los LAZ en `Descargas` y los procesa. Documenta explícitamente "catálogo pero sin enlace disponible" y "sin descarga automática" como estados de bloque. v0.4 experimental, 0★, MIT, 2026-09-23.  
*Límites:* no es CLI, cobertura de descarga parcial, sin API.  
*Lección:* **valida el dolor que ataca `ign-cli`** (no hay forma uniforme de bajar LiDAR PNOA por área) y aporta la lógica de teselado; no es competencia directa de un CLI.

---

## 3. Lo que el IGN/CNIG publica hoy (base empírica para el hueco)

Comprobado por HTTP el 2026-12-17 (User-Agent `ign-cli-research/0.1 (probe)`):

| Recurso | URL | HTTP | Tamaño / resultado |
|---|---|---|---|
| OGC API Features (IGN) | `https://api-features.ign.es/collections?f=json` | 200 | 75.871 B, **11 colecciones** (`administrativeboundary`, `administrativeunit`, `namedplace`, `nuc`, `opob`, `sin_toponimo`, `red_ergnss`, `red_nap`, `red_regente`, `red_roi`, `red_mareografos`) |
| OGC API Features (SCN) | `https://api-features.idee.es/collections?f=json` | 200 | 271.094 B, **38 colecciones** (direcciones, usos del suelo, hidrografía, transporte…) |
| OGC API Coverages | `https://api-coverages.idee.es/collections?f=json` | 200 | 138.705 B, **26 colecciones**: MDT/MDS en 1000/500/200/25/5 m, EPSG:4326/4258/25830/4083 y riesgo de inundación NZ |
| OGC API Processes | `https://api-processes.idee.es/processes` | 200 | 29.745 B (`simplifiedStatistics`, …) — hallado por otro probe del equipo |
| WMS PNOA | `https://www.ign.es/wms-inspire/pnoa-ma?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0` | 200 | `text/xml` |
| WMTS PNOA | `https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetCapabilities&VERSION=1.0.0` | 200 | `text/xml` |
| WFS unidades administrativas | `https://www.ign.es/wfs-inspire/unidades-administrativas?...` | 200 | `text/xml`, `WFS_Capabilities 2.0.0` |
| WFS nomenclátor (NGBE) | `https://www.ign.es/wfs-inspire/ngbe?...` | 200 | `text/xml` |
| WMS Mapa LiDAR (MDS) | `https://wms-mapa-lidar.idee.es/lidar?request=GetCapabilities&service=WMS` | 200 | 11.926 B; **una capa `EL.GridCoverage`** (MDS LiDAR, ráster), no teselas LAS |
| Geocodificador CartoCiudad | `https://www.cartociudad.es/geocoder/api/geocoder/candidates?q=Madrid` | 200 | `application/json` |
| Catálogo Centro de Descargas (LIDAR) | `https://centrodedescargas.cnig.es/CentroDescargas/catalogo.do?Serie=LIDAR` | 200 | HTML 237.050 B; **sin enlaces `.laz`** en el HTML; AJAX interno (`archivosSerie`, `buscarContenido`, `descargaDirS3`) |
| Listado de servicios oficial | `https://centrodedescargas.cnig.es/CentroDescargas/servicios-web` | 200 | 52.535 B; enumera OGC API, WFS (7), WCS (3), ATOM |
| Descarga automática oficial | `https://www.cnig.es/RSSCDD/archivos/ManualDescargaAutomatica.pdf` | 200 | Aplicación **Java Web Start** (`.jnlp`), no CLI |
| CSW IDEE | `https://www.idee.es/csw-inspire/srv/spa/csw?SERVICE=CSW&REQUEST=GetCapabilities` | — | `ConnectionResetError` (104) desde este servidor → **BLOCKED (entorno)** |
| Catálogo ArcGIS REST (IGN) | `https://serviciosgis2.ign.es/servicios/rest/services?f=json` | 200 | 110 B; carpetas `Hosted`, `Poblaciones`, `RedSismica`, `RT`, `SIOSE`, `Utilities` (hallado por otro probe) |

**Lectura:** los datos están repartidos entre **≥ 7 hosts** (`api-features.ign.es`, `api-features.idee.es`, `api-coverages.idee.es`, `api-processes.idee.es`, `www.ign.es`, `servicios.idee.es`, `serviciosgis2.ign.es`, `www.cartociudad.es`, `centrodedescargas.cnig.es`) y **5 familias de protocolo** (OGC API, WMS/WMTS/WFS/WCS, ATOM, ArcGIS REST, HTML/AJAX). Eso es exactamente lo que un CLI puede esconder.

Nota sobre el entorno: en trabajos previos el CNIG bloqueaba la IP del servidor; el 2026-12-17 respondió 200 en todas las rutas probadas, salvo el CSW de IDEE (reset). Se registra como variabilidad del entorno, no como propiedad del servicio.

---

## 4. Análisis crítico de las librerías propuestas

Medido con `/usr/bin/python3 -m pip install --dry-run --ignore-installed --report` (Python 3.12, plataforma `aarch64`, 2026-12-17). "Paquetes" incluye transitivas; "MB" es la suma de tamaños de descarga anunciados por las URLs de ruedas (varía por arquitectura).

| Librería | Versión PyPI (fecha) | Paquetes | Descarga | Licencia | ¿Qué problema resuelve de verdad? | ¿Necesaria para un CLI de consulta? |
|---|---|---|---|---|---|---|
| **click** | 8.5.1 (2026-11-06) | **1** | **0,1 MB** | BSD-3 | Framework CLI, subcomandos, exit codes | **Sí** (o `argparse`, 0 deps). Es el coste mínimo |
| **httpx** | 0.29.0 (2026-11-26) | 7 | 0,6 MB | BSD-3 | Cliente HTTP con timeouts, async para descargas paralelas (HTTP/2 con el extra `h2`) | **Sí, aceptable**; `requests` son 2 paquetes y sobra para MVP |
| **typer** | 0.29.4 (2026-12-16) | 12 | 4,5 MB | MIT | CLI a partir de type hints; arrastra `pydantic`+`pydantic_core`+`rich` | **No**: 45× el tamaño de `click` para ayuda bonita |
| **owslib** | 0.36.0 (2026-06-04) | 10 | 7,2 MB | BSD-3 | Parsea `GetCapabilities` (WMS/WMTS/WFS/WCS/CSW…) a objetos y construye peticiones | **No en el núcleo**: `lxml` son 5,0 MB y el IGN ya ofrece JSON (OGC API). Para el fallback XML basta `xml.etree` |
| **pyproj** | 3.8.0 (2026-09-05) | 2 | 10,2 MB | MIT | Reproyección EPSG:25830/4258/4083 ↔ 4326; datum ETRS89 | **Opcional** (`[geo]`). Para bbox y teselas se puede exigir CRS explícito o usar UTM inversa en Python puro (~50 líneas) |
| **shapely** | 2.2.0 (2026-10-07) | 2 | 17,5 MB | BSD-3 | Intersección/recorte de polígonos, validez | **Opcional**: la intersección bbox–tesela es aritmética de rectángulos; polígonos complejos justificarían el extra |
| **laspy** | 2.7.0 (2026-01-14) | 2 | 15,4 MB | BSD-2 | Leer/escribir LAS/LAZ en Python puro; LAZ requiere extra `lazrs` o `laszip` | **Opcional** (`[lidar]`), solo si hay inspección/recorte; **descargar LAZ no requiere librería** |
| **pdal** | 3.5.5 (2026-07-31) | 2 | 15,3 MB | BSD-3 (bindings) | Pipelines LiDAR (filtros, grids, reproyección) | **No**: el paquete PyPI es *sdist* y "require the PDAL base library installed"; no hay `pdal` en esta máquina. Herramienta externa, no dependencia |
| **gdal** (osgeo) | 3.13.4 (2026-12-11) | — | — | MIT | E/S ráster/vector universal, warps, VRT | **No**: instalación por sdist contra `libgdal` 3.13.4 + headers; `gdalinfo` ausente y `import osgeo` falla aquí. Documentar como binario opcional |
| **rasterio** | 1.5.2 (2026-09-30) | 7 | **53,5 MB** | BSD-3 | Ráster sobre NumPy con GDAL embebido (rueda 37,7 MB) | **No para MVP**: descargar un GeoTIFF no necesita abrirlo. Solo para recorte/reproyección/estadísticas |
| **geopandas** | 1.2.1 (2026-12-02) | 10 | **71,8 MB** | BSD-3 | GeoDataFrame (pandas+pyogrio+pyproj+shapely; `pyogrio` 31,7 MB, `pandas` 11,5 MB) | **No**: es el error clásico de "CLI que es un notebook". GeoJSON se emite con `json` de stdlib |

Stars y salud de las mantenedoras (GitHub API, 2026-12-17): OWSLib 428★ (último push 2026-11-24, BSD-3, 5 issues abiertas → sana y viva); laspy 513★ (2026-05-30, 47 issues); PDAL/python 135★ (2026-07-31); PDAL 1.455★ (2026-12-14); pyproj 1.248★ (2026-12-14); shapely 4.574★ (2026-12-16); geopandas 5.334★ (2026-12-11); rasterio 2.605★ (2026-12-14); GDAL 6.214★ (2026-12-16); httpx 16.027★ (2026-11-26); typer 20.597★ (2026-12-16); click 17.887★ (2026-12-10). **Todas están sanas**; el problema no es mantenimiento, es peso y encaje.

### 4.1 Veredicto por librería

- **OWSLib — no en el núcleo.** Su valor es parsear capacidades XML y construir URLs; el IGN ya expone JSON en `api-features`, `api-coverages` y `api-processes`, y sus WFS devuelven XML que se puede leer con `xml.etree` para el caso puntual de descubrir capas. Además el modelo de OWSLib es síncrono y orientado a sesiones de escritorio, no a un CLI con timeout y JSON estable. Úsese como extra `[ogc]` para `ign-cli capabilities` genérico contra servidores de terceros.
- **pyproj — opcional.** Muy útil si se aceptan coordenadas en lat/lon y se convierten a husos 30/28 para nombrar/consultar teselas, o al revés. 10 MB por la base PROJ. Para el MVP: aceptar `--crs` explícito (4326 o 25830) y rechazar lo demás con error claro es suficiente; añadir pyproj cuando exista `lidar --bbox` con reproyección automática.
- **Shapely — opcional.** Necesaria solo si se aceptan polígonos de usuario. Con bbox (el caso del 90% de las consultas LiDAR) basta aritmética de rectángulos. Nota: arrastra numpy (15,3 MB), así que su coste real es 17,5 MB.
- **GeoPandas — innecesaria.** 71,8 MB para lo que ofrece a un CLI: leer/emitir GeoJSON y hacer unión de teselas. Un CLI que emite JSON debe *no* depender de pandas. Es también lo que hace vulnerable a `trece` (que arrastra geopandas+pandas para escribir un `.gpkg`).
- **Rasterio — innecesaria para consulta.** 53,5 MB (GDAL embebido). Si el CLI descarga coberturas de `api-coverages` (que ya devuelven GeoTIFF/JSON), guardar bytes no exige rasterio. Solo se justifica para `ign-cli dem --clip` o estadísticas de elevación.
- **GDAL — no como dependencia Python.** El binding `gdal` en PyPI es sdist contra la librería del sistema; en esta máquina no está instalada (`gdalinfo` ausente, `import osgeo` falla). Es una herramienta externa que el README puede recomendar (`gdalwarp`, `gdal_merge.py`), no un `install_requires`.
- **laspy — el único aceptable en LiDAR.** Python puro, BSD-2, 15,4 MB dominados por numpy; `laspy[lazrs]` añade LAZ sin compilador ni GDAL. Adecuado como extra para `ign-cli lidar inspect` o recorte local. No es necesario para descargar.
- **PDAL — fuera.** El paquete de PyPI son bindings que exigen `libpdal` del sistema (doc. oficial: "require the PDAL base library installed"); sin `pdal` en la máquina. Solo tiene sentido como herramienta externa documentada.
- **httpx — recomendable.** 0,6 MB, timeouts explícitos, HTTP/2 y `AsyncClient` para descargas en paralelo con límite de concurrencia. Alternativa: `requests` (2 paquetes, ya ubicuo) o `urllib` (0). Lo importante es no meter los dos.
- **Typer — no.** 12 paquetes y 4,5 MB (pydantic, pydantic_core, rich, pygments) para lo que `click` hace con 0,1 MB. Si se quiere ayuda rica, `click` + salida JSON propia. Si se busca cero dependencias, `argparse`.
- **Click — recomendable.** 1 paquete, BSD-3, `CliRunner` para tests, códigos de salida controlables, sin magia de tipos.

### 4.2 Mínimo útil para el MVP (sin dependencias geoespaciales pesadas)

```text
Núcleo (obligatorio)          click 8.5           1 pkg   0,1 MB   BSD-3
                              httpx 0.29          7 pkgs  0,6 MB   BSD-3
                              json, xml.etree, argparse, csv, hashlib  (stdlib)
                              → 8 paquetes, ~0,7 MB

Extras opcionales (pip install ign-cli[geo], [lidar], [ogc])
  [geo]    pyproj (10,2 MB) + shapely (17,5 MB)   reproyección y polígonos
  [lidar]  laspy[lazrs]                           inspección/recorte LAZ
  [ogc]    owslib (7,2 MB)                        capacidades OGC genéricas

Nunca en el núcleo: geopandas (71,8 MB), rasterio (53,5 MB), gdal, pdal
```

Con ese núcleo se pueden implementar, contra JSON y XML ligeros: `search` (OGC API Features, WFS), `describe`/`collections`, `get`/`download` (features, coberturas), `geocode` (CartoCiudad), `elevation` (coverages), `lidar tiles --bbox` (lógica de rejilla) y salida `--json` con `--quiet`, códigos de salida estables y un campo `attribution` en cada respuesta. Nada de eso requiere GDAL, numpy ni pandas.

---

## 5. Qué aportaría `ign-cli` que no está cubierto

Concreto, y cada punto contrastado con lo existente:

1. **Un único CLI para ≥ 7 hosts y 5 protocolos.** Hoy: `api-features.ign.es` (11 colecciones), `api-features.idee.es` (38), `api-coverages.idee.es` (26), `api-processes.idee.es`, WMS/WMTS/WFS de `www.ign.es`, WFS/WCS de `servicios.idee.es`, ArcGIS REST de `serviciosgis2.ign.es`, geocodificador de `www.cartociudad.es` y catálogo HTML de `centrodedescargas.cnig.es`. Ningún competidor (ni `geocontext` en Francia, ni `IGN-IGME-MCP` en España) cubre el conjunto; `IGN-IGME-MCP` ni siquiera toca descargas o el Centro de Descargas.
2. **Geometrías normalizadas y salida uniforme.** Todos los servicios devuelven formatos distintos (GML, JSON-FG, GeoJSON, ArcGIS JSON, HTML). `trece` entrega `.gpkg` por provincia (pesado, exige geopandas); `IGN-IGME-MCP` compone **imágenes**; los MCP hosted devuelven el GeoJSON crudo de la API. Un CLI que canónicamente emita `{"crs":"EPSG:4326","type":"FeatureCollection","features":[...],"source":{...},"attribution":"..."}` en todos los subcomandos es un hueco claro.
3. **LiDAR PNOA por bbox.** No hay nada: 0 resultados para `mcp pnoa`, `laz pnoa`, `pnoa lidar` CLI; lo existente son apps (`Mapa_LIDAR`) y plugins de procesado (`SilviLiDAR`, `cartolidar`). Además, no aparecen huellas de teselas LiDAR en las colecciones OGC API comprobadas (`api-features` no las tiene; `api-coverages` solo rásteres; `wms-mapa-lidar` expone una única capa `EL.GridCoverage`). El paralelo internacional demuestra que es posible y útil: **USGS TNMAccess** devuelve JSON por bbox (`GET https://tnmaccess.nationalmap.gov/api/v1/products?datasets=Lidar+Point+Cloud+(LPC)&bbox=...` → HTTP 200, `total=235` para un bbox de prueba en Colorado, 2026-12-17), y `USGS-LiDAR-CLI-Tool` / `ea_lidar` / `lidarhd_ign_downloader` / `LidarDownloaderUK` existen precisamente para eso. `ign-cli lidar tiles --bbox ... --year ... --format json` → lista de teselas, años, densidades y URL de descarga sería el diferenciador más fuerte.
4. **Altitud en un punto y perfiles.** Solo `api-coverages.idee.es` (MDT 5–1000 m en 25830/4258/4083/4326) lo permite hoy vía OGC API; no hay CLI que lo envuelva. `geocontext` (Francia) tiene `altitude` y `swisstopo-mcp` tiene servicio de alturas: es paridad pendiente, barata de implementar.
5. **Geocodificación de direcciones con salida JSON y códigos de salida.** `CartoCiudad` responde JSON (`/geocoder/api/geocoder/candidates`) pero sus clientes están muertos: `PyCiudad` no está en PyPI (404) y `pycartociudad` es de 2020-12-15 (GPL-3.0). Integrar geocodificación + reverse en el mismo CLI que el resto de capas no existe.
6. **Descarga reproducible sin Java ni navegador.** El método oficial es una app Java `.jnlp`; `trece` usa Playwright; `Mapa_LIDAR` solo automatiza dos comunidades. Un CLI que documente el patrón (incluidos los endpoints internos `archivosSerie` / `descargaDirS3`, con aviso de no documentados), verifique tamaño/hash y permita reanudar, aporta algo que hoy no ofrece nadie — con el riesgo de §6.
7. **Procedencia y atribución por respuesta.** El README de `IGN-IGME-MCP` documenta que el IGN exige la forma literal `PNOA 2023 CC-BY 4.0 scne.es` (prefijada por "Obra derivada de" si se modificó) y que componer cuenta como derivar. Un CLI que incluya `attribution` y `license` en cada salida operacionaliza la obligación legal; ningún CLI existente lo hace.
8. **MCP opcional con orden `mcp`** (requisito de Reforma Digital): el núcleo puede exponerse como MCP siguiendo el patrón de `geocontext`/`IGN-IGME-MCP`/`swisstopo-mcp` (herramientas tipadas, read-only, sin claves). No hay MCP español de IGN que cubra datos y LiDAR.
9. **Descubrimiento unificado.** No existe `ign-cli search "pnoa lidar"` que cruce catálogo del CNIG + CSW/IDEE + colecciones OGC API. `Sheetline` (visor, 148 capas WMS/WMTS, 0★, 2026-12-05) y `leaflet-providersESP` (6★) resuelven el lado visual, no el de línea de comandos.

---

## 6. Riesgos

| Riesgo | Evidencia | Impacto | Mitigación |
|---|---|---|---|
| **Solapamiento con `IGN-IGME-MCP`** | 113 herramientas, consulta OGC/ArcGIS del IGN, perfiles y procedencia; 0★ pero bien construido (155 ficheros, CI, Docker) | Medio: cubriría "consulta" si madura | Posicionar `ign-cli` en datos/descargas/LiDAR y salida estructurada; considerar contribuir en vez de duplicar |
| **MCP hosted de MCPStamp sobre `api-features.ign.es`** | 5 herramientas, Worker de Cloudflare, sin necesidad de claves; directorio comercial (menciona plan de $490) | Bajo-medio en alcance, medio en ruido | No competir en "5 tools sobre api-features"; nuestro valor es multi-fuente + ficheros |
| **Que el IGN lo haga** | `ignfab/geocontext` es del propio IGN francés (prototipo en incubación); `IGN-CNIG` tiene org en GitHub (5 repos) | Medio | Mantenerlo ligero y comunitario; el histórico de la org española (último push 2025-01-14) sugiere ventana de tiempo |
| **Licencias** | `trece` Apache-2.0 (bien); `geocontext` MIT (bien); `swisstopo-mcp` MIT; pero `ign-dem-grabber`, `SilviLiDAR`, `cartolidar`, `happign`, `pycartociudad` son GPL-3.0; `IGN-CNIG/API-CNIG` e `IDEESpain/Cartociudad` son EUPL-1.2; `Geoplateforme/sdk-entrepot` AGPL-3.0 | Alto si se copia código | Reforma Digital exige licencia compatible MIT: **reutilizar solo MIT/Apache/BSD** (`geocontext`, `swisstopo-mcp`, `PyCiudad`, `Mapa_LIDAR`, `IGN-IGME-MCP`); GPL/EUPL/AGPL solo como referencia de comportamiento, sin copiar |
| **Datos no son código** | IGN publica bajo CC BY 4.0 con forma literal de atribución (`PNOA 2023 CC-BY 4.0 scne.es`, "Obra derivada de" si se modifica) | Legal | Campo `attribution` obligatorio en toda respuesta; test que lo exija |
| **Endpoints internos no documentados** | El catálogo del CNIG (HTML 237 KB) usa AJAX `archivosSerie`, `buscarContenido`, `descargaDirS3`; no aparecen en `servicios-web`; el "manual oficial" es Java `.jnlp` | Alto (fragilidad) | Aislar en un adaptador con tests de contrato; detectar cambios y degradar con mensaje claro; no scrapear con navegador si se puede evitar |
| **Catálogo LiDAR sin API de huellas** | Ni `api-features` (11) ni `api-coverages` (26) tienen teselas LiDAR; el HTML no expone `.laz` | Alto para la feature estrella | Implementar teselado con la rejilla oficial documentada por el propio IGN (bloques 2×2 km; lo describe `Mapa_LIDAR`) y verificar contra el catálogo; asumir que la lista puede requerir consulta por municipio/hoja |
| **Bloqueo por IP / cortesía** | Antecedente del propio equipo: `centrodedescargas.cnig.es` bloqueó IPs de datacenter; hoy 2026-12-17 respondió 200; CSW de IDEE dio `ConnectionResetError` | Medio | Timeout 20–30 s, UA identificable, backoff, caché local de capacidades, concurrencia limitada, `--dry-run` |
| **Mantenimiento de terceros pobres** | `trece` 0 commits/90d desde su alpha; `PyCiudad` sin PyPI; `cartolidar` PyPI 2022; `ign-dem-grabber` parado 2024-12; `IGN-IGME-MCP` 1 día de commits; `ign-apicarto-mcp-server` parado 2025-12 | Bajo (no dependemos de ellos) pero indica nicho sin consolidar | No depender de esos paquetes; vendorizar solo lo MIT con tests propios |
| **Cobertura de idioma/mercado** | Catastro tiene ≥ 8 MCP (saturado); IGN/CNIG tiene 3 piezas incipientes | Oportunidad + ruido | Enfocarse en lo que nadie hace (LiDAR, altimetría, descargas, JSON estable) |

---

## 7. Fuentes

### 7.1 Repositorios (GitHub REST API, 2026-12-17)

| Repo | HTTP | Stars | Push | Licencia | Último commit | Commits 90d | Release |
|---|---|---|---|---|---|---|---|
| ignfab/geocontext | 200 | 36 | 2026-12-15 | MIT | 2026-12-15 | 23 | v0.10.0 (2026-12-15) |
| ernestofgonzalez/trece | 200 | 4 | 2025-05-23 | Apache-2.0 | 2025-05-23 | 0 | v0.0.0a1 (2025-05-23) |
| martgnz/ign-dem-grabber | 200 | 17 | 2024-12-30 | GPL-3.0 | 2024-12-30 | 0 | — |
| MiCalvo/Mapa_LIDAR | 200 | 0 | 2026-09-23 | MIT | 2026-09-23 | 3 | v0.4.0 (2026-09-23) |
| silvilidar/SilviLiDAR | 200 | 12 | 2026-02-13 | GPL-3.0 | 2026-02-13 | 0 | — |
| PedroOrtix/PyCiudad | 200 | 1 | 2025-06-28 | MIT | 2025-06-28 | 0 | — |
| PyLadiesMadrid/pycartociudad | 200 | 4 | 2020-12-19 | GPL-3.0 | 2020-12-19 | 0 | — |
| davidcervigonluna/IGN-IGME-MCP | 200 | 0 | 2026-09-02 | NOASSERTION (README: MIT) | 2026-09-02 | 0 | — |
| CabhuDev/mcp_Catastro | 200 | 7 | 2026-10-17 | MIT | 2026-10-17 | 1 | — |
| IGN-CNIG/API-CNIG | 200 | 4 | 2025-01-14 | EUPL-1.2 | — | — | — |
| IDEESpain/Cartociudad | 200 | 7 | 2026-12-11 | EUPL-1.2 | 2026-07-08 | 0 | v1.1.0-docker (2026-11-23) |
| omuo/Sheetline | 200 | 0 | 2026-12-05 | MIT | — | — | — |
| martgnz/es-atlas | 200 | 68 | 2024-02-11 | MIT | 2024-02-10 | 0 | v0.6.0 (2024-02-10) |
| paul-carteron/happign | 200 | 39 | 2026-02-25 | GPL-3.0 | 2026-02-25 | 0 | v0.3.8 (2026-02-19) |
| InseeFrLab/pynsee | 200 | 93 | 2026-10-30 | MIT | 2026-10-18 | 3 | v0.3.0-correct (2026-10-18) |
| cusicand/lidarhd_ign_downloader | 200 | 24 | 2026-04-27 | Apache-2.0 | 2026-04-16 | 0 | v3.1.0 (2025-04-16) |
| malkreide/swisstopo-mcp | 200 | 12 | 2026-11-22 | MIT | 2026-11-22 | 35 | v0.5.1 (2026-10-31) |
| DHersh3094/USGS-LiDAR-CLI-Tool | 200 | 10 | 2025-05-25 | GPL-3.0 | 2025-05-25 | 0 | — |
| philwilkes/ea_lidar | 200 | 7 | 2025-03-24 | MIT | 2025-03-24 | 0 | — |
| julienkalamon/ign-apicarto-mcp-server | 200 | 13 | 2025-12-02 | MIT | — | — | — |
| ignfab/mcp-carto | 200 | 7 | 2026-11-12 | MIT | — | — | — |

### 7.2 Paquetes PyPI (JSON API, 2026-12-17)

| Paquete | HTTP | Versión | Última subida | Licencia | Requires-Python |
|---|---|---|---|---|---|
| trece | 200 | 0.0.0a1 | 2025-05-23 | Apache-2.0 | >=3.10 |
| cartolidar | 200 | 0.0a14 | 2022-07-20 | GPL-3.0 | >=3.7 |
| ign-lidar-hd | 200 | 4.1.18 | 2026-08-17 | MIT | >=3.8 |
| pycartociudad | 200 | 0.1.0 | 2020-12-15 | GPL-3.0 | >=3.5 |
| PyCiudad | **404** | — | — | — | — |
| ign-cli | **404** | — | — | — | — |
| pnoa | **404** | — | — | — | — |
| cnig | **404** | — | — | — | — |
| owslib | 200 | 0.36.0 | 2026-06-04 | BSD-3 | >=3.12 |
| pyproj | 200 | 3.8.0 | 2026-09-05 | MIT | >=3.12 |
| shapely | 200 | 2.2.0 | 2026-10-07 | BSD-3 | >=3.11 |
| geopandas | 200 | 1.2.1 | 2026-12-02 | BSD-3 | >=3.11 |
| rasterio | 200 | 1.5.2 | 2026-09-30 | BSD-3 | >=3.12 |
| gdal | 200 | 3.13.4 | 2026-12-11 | MIT | >=3.8 |
| laspy | 200 | 2.7.0 | 2026-01-14 | BSD-2 | >=3.10 |
| pdal | 200 | 3.5.5 | 2026-07-31 | BSD (bindings) | >=3.9 |
| httpx | 200 | 0.29.0 | 2026-11-26 | BSD-3 | >=3.10 |
| typer | 200 | 0.29.4 | 2026-12-16 | MIT | >=3.11 |
| click | 200 | 8.5.1 | 2026-11-06 | BSD-3 | >=3.10 |

Búsqueda HTML de PyPI (`https://pypi.org/search/?q=...`): **BLOCKED** — responde 200 con "Client Challenge" JavaScript (3.036 B) para `pnoa`, `cnig` e `ign`. Por eso el descubrimiento se hizo vía GitHub + búsqueda web y la verificación vía JSON API.

### 7.3 npm (registry + api.npmjs.org, 2026-12-17)

| Paquete | Versión | Publicado | Licencia | Descargas 30d | Notas |
|---|---|---|---|---|---|
| es-atlas | 0.6.0 | 2024-02-10 | MIT | 50.108 | TopoJSON pregenerado del IGN; datos, no herramienta |
| @ignfab/geocontext | 0.10.0 | 2026-12-15 | MIT | 554 | MCP Géoplateforme (FR) |
| mcp-catastro-espana | 1.0.0 | 2026-11-23 | MIT | 487 | MCP Catastro (RefCatastral.es) |
| mcp-catastro | 1.0.2 | 2026-08-11 | MIT | 117 | MCP Catastro (MrGo2) |
| api-cnig-create-plugin | 1.1.0 | 2024-10-14 | EUPL | 69 | CLI oficial para generar plugins del visualizador API CNIG |
| find-ign-map | 1.0.5 | 2023-05-29 | MIT | 64 | Enlace a mapa IGN por punto GPS |

Búsquedas npm: `ign cnig` (147 resultados, dominados por el CNIG francés y homónimos), `pnoa` (1 resultado, irrelevante), `catastro` (15, varios MCP), `pnoa lidar` (268, genéricos de LiDAR/mapas, ninguno de PNOA).

### 7.4 Consultas GitHub (nº de resultados totales, 2026-12-17)

| Consulta | Total | Hallazgos útiles |
|---|---|---|
| `cnig` | 95 | `IGN-CNIG/API-CNIG` (4★); `cnigfr/*` es el CNIG **francés** (no confundir) |
| `pnoa` | 54 | `SilviLiDAR`, `Mapa_LIDAR`, `almeria-isometric` |
| `mcp pnoa` / `mcp cnig` / `mcp iberpix` / `mcp geoeuskadi` | 0 / 0 / 0 / 0 | vacío |
| `mcp ign` | 66 | `ign-apicarto-mcp-server` (FR), `ignfab/mcp-carto`, `mcp-datagouv-ign` |
| `mcp geospatial` | 484 | `sparkgeo/geo-mcp-servers` (279★), `gdal-mcp` (87★), `gis-mcp` (212★) |
| `catastro mcp` | 25 | 8+ servidores MCP de Catastro |
| `cartociudad` | 27 | `trece`, `PyCiudad`, `pycartociudad`, `IDEESpain/Cartociudad` |
| `ign download` | 86 | `pynsee`, `happign`, `lidarhd_ign_downloader`, `ign-dem-grabber`, `PointCloudFR` |
| `ign-cli` | 253 | ninguno del IGN español (homónimos de Ignite/CodeIgniter) |
| `geoplateforme` | 36 | `geocontext`, `sdk-entrepot`, `cartes.gouv.fr` |
| `usgs cli` | 69 | `USGS-LiDAR-CLI-Tool` (10★) |
| `swisstopo mcp` | 8 | `swisstopo-mcp` (12★), `swiss-geodata-mcp` |
| `environment agency lidar` | 14 | `ea_lidar` (7★) |
| `lidar downloader` | 32 | `lidarhd_ign_downloader` (24★), `LidarDownloaderUK`, `LidarSloveniaDataDownloader` |

### 7.5 Endpoints oficiales (sondeo HTTP, 2026-12-17)

Detalle y códigos en §3. Origen de URLs: `https://centrodedescargas.cnig.es/CentroDescargas/servicios-web` (HTTP 200, 52.535 B), `https://pnoa.ign.es/pnoa-lidar/visualizadores-y-servicios-web`, perfiles de `IGN-IGME-MCP` y `https://api-features.ign.es/openapi`. El listado de `servicios-web` también referencia ATOM (`https://www.ign.es/atom/ds.es.xml`) y WCS (`servicios.idee.es/wcs-inspire/mdt`, `wcs-mds.idee.es/mds`, `wcs-pendientes.idee.es/pendientes`); no se descargaron.

### 7.6 Búsquedas web (2026-12-17)

- "servidor MCP IGN España CNIG" → Glama (MCPStamp) y `IGN-IGME-MCP`.
- "IGN CNIG API descargas automatizadas" → `ManualDescargaAutomatica.pdf`, página `servicios-web`, `api-features.ign.es/openapi`.
- "PNOA LiDAR índice teselas" → `pnoa.ign.es`, `centrodedescargas…/lidar-tercera-cobertura`, `wms-mapa-lidar.idee.es/lidar`.
- "pypi pnoa lidar descargar" → `cartolidar`, `ign-lidar-hd` (Francia).

---

## 8. Reproducibilidad

Scripts en `probes/` (ejecutados el 2026-12-17):

| Script | Qué hace |
|---|---|
| `probes/github_search.py` | Búsqueda de repositorios (`/search/repositories`) con estrellas, push, licencia, descripción |
| `probes/repo_details.py` | Ficha de repo: metadatos + README (API) |
| `probes/repo_activity.py` | Último commit, commits en 90 días, última release |
| `probes/pypi_npm.py` | PyPI JSON por paquete; búsqueda npm con fechas y descripción |

Muestras en `samples/`: `api-features-collections-summary.json` (11 colecciones), `wms-mapa-lidar-capabilities-head.xml` (20 KB de capacidades WMS). El resto de cifras (pip dry-run, HTTP de endpoints) están en las tablas y se reproducen con los comandos de §4 y §3.

Comandos clave:

```bash
gh auth status
python3 probes/github_search.py "pnoa" "mcp pnoa" "ign-cli"
python3 probes/repo_details.py ignfab/geocontext davidcervigonluna/IGN-IGME-MCP
python3 probes/repo_activity.py ernestofgonzalez/trece ignfab/geocontext
python3 probes/pypi_npm.py pypi owslib geopandas rasterio laspy pdal
python3 probes/pypi_npm.py npm "ign cnig" "catastro"
/usr/bin/python3 -m pip install --dry-run --ignore-installed --report /tmp/rep.json geopandas
curl -s -o /dev/null -w '%{http_code}\n' 'https://api-features.ign.es/collections?f=json'
```

---

## 9. Conclusión operativa

1. **Hueco confirmado** en la intersección "IGN/CNIG + LiDAR + descargas + JSON estable + MCP opcional": a 2026-12-15 no hay nada que lo cubra; lo más cercano es `trece` (un producto, alpha, parado) y `IGN-IGME-MCP` (consulta sin datos ni LiDAR).
2. **MVP** sin dependencias geoespaciales pesadas: `click` + `httpx` + stdlib (≈ 0,7 MB, 8 paquetes). Extras `[geo]`, `[lidar]`, `[ogc]`; nunca `geopandas`/`rasterio`/`gdal`/`pdal` en el núcleo.
3. **Diferenciadores** por orden de valor: LiDAR PNOA por bbox (nadie lo hace, el patrón USGS TNMAccess demuestra la forma), integración multi-endpoint, geometrías/JSON normalizados con atribución, altitud por coberturas, descarga reproducible sin Java/Playwright.
4. **Riesgos** a gestionar desde el diseño: endpoints internos no documentados del Centro de Descargas (aislar adaptador), licencias GPL/EUPL del ecosistema (no copiar código; solo MIT/Apache/BSD), solapamiento con `IGN-IGME-MCP` (posicionarse en datos y aportar en vez de duplicar) y cortesía/bloqueo por IP.
