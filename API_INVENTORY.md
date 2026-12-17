# Inventario de APIs y servicios de IGN, CNIG e IDEE

Investigación empírica para `ign-cli`. **Fecha de trabajo: 2026-12-15** (ejecución 2026-12-17 UTC), directorio `/home/ubuntu/workspace/proyectos/ign-cli/`. Todas las cifras de HTTP, bytes y tiempos salen de `probes/api_*.py` y están volcadas en `samples/api_*.json`.

## Metodología

- Puntos de entrada probados: `https://api-processes.idee.es`, `https://api-features.ign.es`, `https://api-maps.ign.es`, `https://centrodedescargas.cnig.es`, `https://www.idee.es`, `https://datos.gob.es`.
- Además se descubrieron por la página oficial de servicios IDE del IGN (`https://www.ign.es/web/ide-area-nodo-ide-ign`) y del CNIG (`servicios-web`): `api-features.idee.es`, `api-maps.idee.es`, `api-coverages.idee.es`, WMS/WFS/WCS/WMTS, ATOM, CSW, teselas TMS/XYZ/MVT y ArcGIS REST (`serviciosgis2.ign.es`, `certiserviciosgis.ign.es`).
- Cada prueba: GET (o POST para procesos) con `User-Agent: ign-cli-research/0.1 (probe)`, timeout 30-90 s, pausas de 0,6-1 s entre peticiones, sin descargas masivas. Las respuestas grandes se leen con tope y se indica.
- Estados: **VERIFIED** = petición real con datos válidos; **PARTIAL** = metadatos/parte del flujo funciona y otra parte falla (se detalla); **DOCUMENTED** = solo atributos leídos de documentación/capabilities, sin ejecución; **BLOCKED** = existe pero no se pudo usar (403/520/CAPTCHA); **UNAVAILABLE** = no existe.

**80 servicios inventariados**: 64 VERIFIED, 7 PARTIAL, 7 DOCUMENTED, 2 BLOCKED, 0 UNAVAILABLE.

## Hallazgos clave

1. **Las tres APIs OGC son anónimas, rápidas y sin cuota visible.** No hay `Retry-After`, `X-RateLimit` ni claves en ninguna respuesta. `api-features.ign.es` (11 colecciones), `api-features.idee.es` (38), `api-maps.ign.es` (2), `api-maps.idee.es` (10), `api-coverages.idee.es` (26), `api-processes.idee.es` (11 procesos).
2. **Elevación por coordenada y perfiles funcionan de verdad vía OGC API - Processes** (`getElevation`, `elevationProfile`, `bufferElevation`, `simplifiedStatistics`), con respuesta JSON síncrona en ~1 s. `elevationProfile` exige `GEOMETRYCOLLECTION`/`MULTIPOINT` (un `LINESTRING` devuelve el error lógico dentro de un HTTP 200).
3. **`coordinatesTransform` funciona pero solo con `points` como array JSON `[x, y]`** (un punto por petición). El ejemplo del `openapi` es la referencia; con string devuelve HTTP 200 y cuerpo de error `InvalidParameterValue`.
4. **El Centro de Descargas está parcialmente abierto**: catálogo, detalle y listado paginado (`archivosSerie`) responden sin autenticación, pero la descarga del fichero exige reCAPTCHA v3 (`preAutorizarDescarga`/`initDescargaDir` sin token → 403). No hay endpoint de descarga directa para agentes. En esta máquina **no** hubo bloqueo de IP.
5. **Los WFS del IGN solo sirven GML** (`outputFormat=application/json` → 400 *not configured to handle...*). Para JSON/GeoJSON de hidrografía, transporte, direcciones o SIOSE usar `api-features.idee.es`.
6. **Los WMS de GeoServer pueden exigir prefijo de namespace** (`geofisica:Ultimos10dias` funciona, `Ultimos10dias` no).
7. **Descubrimiento inesperado de valor**: ArcGIS REST en `serviciosgis2.ign.es` (terremotos históricos, SIOSE, CORINE, poblaciones, teselas vectoriales) y `certiserviciosgis.ign.es` (SignA, redes geodésicas, RT viario, parques nacionales), con `query` JSON directo; y teselas XYZ (terrain-RGB), TMS, MVT y WMTS de LiDAR.
8. **`api-coverages.idee.es` no permite descargar coberturas** en las pruebas (bbox → 500; sin subset → 500 'too large'; subset → cierre de conexión), aunque sí publica colecciones, extent y schema.
9. **El CSW del IGN (`www.ign.es/csw-inspire/...`) devuelve 520**; el CSW de IDEE funciona y sirve ISO 19139 y los metadatos de los propios conjuntos (p. ej. `spaignMDT05`).
10. **`www.ign.es/atom/ds.es.xml` es la vía de descarga directa sin CAPTCHA** para NGBE, hidrografía y unidades administrativas; los LiDAR/MTN/ortofotos no están ahí.

## Tablas por familia

Cada fila remite a la ficha completa (incluida la prueba concreta con fecha, HTTP y bytes) en `samples/api_inventory_servicios.json`. En la columna *Endpoint* se omite el esquema y el host para no partir la tabla; el host completo está en el JSON.

### 1. Elevación, MDT, MDS y LiDAR

| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |
|---|---|---|---|---|---|---|---|---|---|---|
| `ogcproc-getelevation` | Altitud de puntos (getElevation) | IDEE/IGN | OGC API - Processes 1.0 (sync-execute) | `POST api-processes.idee.es/processes/getElevation/execution` | {"inputs":{"geom":"POINT(lon lat) \| MULTIPOINT((..),(..)) (WKT)","formato":"wkt\|geojson","crs":4326,"withCoord":true,"outputFormat":"array\|geom"}} | JSON: {id:'GetElevacion', values:[[lon,lat,alt_m],...]} | Ninguna (anónimo) | Baja | Muy alta | **VERIFIED** |
| `ogcproc-elevationprofile` | Perfil de elevación (elevationProfile) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/elevationProfile/execution` | {"inputs":{"geom":"GEOMETRYCOLLECTION(POINT..) \| MULTIPOINT(..) (WKT)","formato":"wkt\|geojson","crs":4326,"distance":200,"withCoord":true,"withDistances":true}} | JSON: {id:'ElevationProfile', crs, values:[[lon,lat,alt],...], distancias_sub:[...]} | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `ogcproc-bufferelevation` | Área de influencia con estadísticas de altitud (bufferElevation) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/bufferElevation/execution` | {"inputs":{"geom":"POINT(..) WKT","formato":"wkt","crs":4326,"distancia":500,"estadisticas":true}} | GeoJSON Feature (Polygon) + properties min/max/avg/std | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `ogcproc-simplifiedstatistics` | Estadísticas de altitud de un polígono/bbox (simplifiedStatistics) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/simplifiedStatistics/execution` | {"inputs":{"bbox":[-3.71,40.41,-3.69,40.42],"crs":4326}} o {"inputs":{"geom":"POLYGON(...)","formato":"wkt\|geojson\|gml\|ascii","crs":4326}} | JSON: {id:'SimplifiedStatistics', values:{min,max,avg,std}} | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wcs-mdt` | WCS Modelos Digitales del Terreno (MDT 5/25/200/500/1000 m) | IGN/CNIG | WCS 2.0.1 | `GET servicios.idee.es/wcs-inspire/mdt?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&COVE…` | COVERAGEID: Elevacion25830_{5,25,200,500,1000}; SUBSET=X/Y en EPSG:25830; FORMAT=image/tiff | GeoTIFF (image/tiff) | Ninguna (anónimo) | Media | Alta (raster) | **VERIFIED** |
| `wcs-pendientes` | WCS Modelo Digital de Pendientes (MDP05) | IGN/CNIG | WCS 2.0.1 | `GET wcs-pendientes.idee.es/pendientes?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCapabilities` | COVERAGEID: mdp05 (GetCoverage sigue la misma mecánica SUBSET=X/Y que wcs-mdt) | GeoTIFF (image/tiff) | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wcsmdt-describe` | WCS MDT DescribeCoverage/formatos | IGN/CNIG | WCS 2.0.1 | `GET ...?REQUEST=DescribeCoverage&COVERAGEID=Elevacion25830_5` | COVERAGEID | XML | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `apicov-mdt` | API-Coverages SCNE (MDT 5-1000 m en 4258/4326/25830/4083 + peligrosidad inundación) | SCNE/IGN/CNIG | OGC API - Coverages 1.0 | `GET api-coverages.idee.es/collections/{id}/coverage?bbox=...&f=COG` | colecciones: EL.ElevationGridCoverage_<crs>_<res>[_PB\|_C], NZ.HazardAreaRiversFloodT{10,100,500}_25830, NZ.HazardAreaCoastalFloodT{100,500}_25830, EL.GridCoverage.ARPSI_25830; parámetros: bbox, bbox-crs, f=json\|COG, subset (sintaxis no estable) | COG/GeoTIFF (según enlace rel=coverage '?f=COG') | Ninguna (anónimo) | Alta | Baja mientras la descarga falle | **PARTIAL** |
| `wmts-mdt` | WMTS MDT (Elevaciones / Relieve) | IGN | WMTS 1.0.0 | `GET servicios.idee.es/wmts/mdt?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=EL.Eleva…` | LAYER: EL.ElevationGridCoverage, Relieve; TILEMATRIXSET: InspireCRS84Quad, EPSG:4326, EPSG:4258, EPSG:25830, GoogleMapsCompatible | PNG (tiles 256) | Ninguna (anónimo) | Media | Alta | **PARTIAL** |
| `wms-mdt` | WMS MDT (curvas de nivel, puntos acotados) | IGN | WMS 1.3.0 | `GET servicios.idee.es/wms-inspire/mdt?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=EL…` | LAYERS: EL.ContourLine, EL.SpotElevation (y estilos) | PNG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `xyz-mdt` | Teselas XYZ de DEM (raster-dem, terrain RGB) | IGN/IDEE | XYZ (tiles raster) | `GET xyz-mdt.idee.es/1.0.0/raster-dem/13/4011/3079.png` | z, x, y (Web Mercator) | PNG 512x512 | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `apiprocess-stats` | Estadísticas de elevación (procesos) | IDEE/IGN | OGC API - Processes 1.0 | `POST /processes/simplifiedStatistics/execution \| bufferElevation \| elevationProfile` | ver fichas ogcproc-* | JSON/GeoJSON | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `tms-relieve` | TMS Relieve | IGN | TMS | `GET tms-relieve.idee.es/1.0.0/relieve/13/4011/5114.jpeg` | z,x,-y | JPEG | Ninguna (anónimo) | Media | Alta | **DOCUMENTED** |
| `wcs-mds` | WCS Modelo Digital de Superficies (MDS 5/2,5 m) | IGN/CNIG | WCS 2.0.1 | `GET wcs-mds.idee.es/mds?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&COVERAGEID=mds05&S…` | COVERAGEID: mds05 (5 m), mdsn_e025, mdsn_v025 (2,5 m normalizada/vegetada?) | GeoTIFF | Ninguna (anónimo) | Media | Alta (raster) | **VERIFIED** |
| `cnig-lidar` | Centro de Descargas CNIG: PNOA LiDAR (1ª/2ª/3ª cobertura, LAZ por hoja 1x1 km) | CNIG | HTTP/HTML + AJAX interno | `GET /CentroDescargas/lidar-tercera-cobertura (catálogo) ; POST /CentroDescargas/archivos…` | archivosSerie (POST form): numPagina, codAgr=MOMDT, codSerie=LIDA3, coordenadas, codComAutonoma, codProvincia, codIne, codTipoArchivo, numHoja... | HTML (tabla); ficheros LAZ/COG servidos por descarga directa | Ninguna (anónimo) | Alta | Alta | **PARTIAL** |
| `wmts-lidar` | WMTS Modelo Digital de Superficies LiDAR (DSM) | IGN | WMTS 1.0.0 | `GET wmts-mapa-lidar.idee.es/lidar?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=EL.Gr…` | LAYER: EL.GridCoverageDSM; TILEMATRIXSET: EPSG:4258, EPSG:4326, GoogleMapsCompatible, InspireCRS84Quad | PNG (256) | Ninguna (anónimo) | Alta | Alta | **VERIFIED** |
| `pnoa-lidar-doc` | PNOA LiDAR: productos y descarga (documentación) | IGN | HTML | `GET pnoa.ign.es/pnoa-lidar/productos-a-descarga` | - | HTML | Ninguna (anónimo) | Alta | Alta | **DOCUMENTED** |

### 2. Ortofotos, cartografía topográfica y teselas

| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |
|---|---|---|---|---|---|---|---|---|---|---|
| `wms-pnoa-ma` | WMS Ortoimágenes PNOA máxima actualidad (+ Sentinel2) | IGN | WMS 1.3.0 | `GET www.ign.es/wms-inspire/pnoa-ma?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=OI.Or…` | LAYERS: OI.OrthoimageCoverage, OI.MosaicElement | JPEG/PNG | Ninguna (anónimo) | Baja | Alta (mapas) | **VERIFIED** |
| `wms-pnoa-historico` | WMS Ortofotos históricas y PNOA anual | IGN | WMS 1.3.0 | `GET www.ign.es/wms/pnoa-historico?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities` | capas por año: PNOA2024, PNOA2023... y series históricas (7 bloques <Layer> en capabilities) | JPEG/PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-pnoa-provisionales` | WMS Ortofotos provisionales/rápidas PNOA | IGN | WMS 1.3.0 | `GET wms-pnoa.idee.es/pnoa-provisionales?SERVICE=WMS&REQUEST=GetCapabilities` | OI.MosaicElement, OrtofotosRapidasBncTorrent... | JPEG/PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wmts-pnoa-ma` | WMTS Ortoimágenes PNOA máxima actualidad | IGN | WMTS 1.0.0 | `GET www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=OI.Orthoima…` | LAYER: OI.OrthoimageCoverage; TILEMATRIXSET: EPSG:25828, 25829, 25830, 25831, 3857 | JPEG | Ninguna (anónimo) | Baja | Alta (mapas) | **VERIFIED** |
| `tms-pnoa-ma` | TMS Ortofotos PNOA máxima actualidad | IGN | TMS (OGC Tile Map Service 1.0.0) | `GET tms-pnoa-ma.idee.es/1.0.0/pnoa-ma/13/4011/5114.jpeg` | z, x, -y (Web Mercator) | JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-fototeca` | WMS Fototeca digital del CNIG (vuelos históricos) | CNIG | WMS 1.3.0 | `GET wms-fototeca.idee.es/fototeca?SERVICE=WMS&REQUEST=GetCapabilities` | capas por vuelo: infoVuelos, ruizDeAlda_1929_30... | JPEG/PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-satelites-historicos` | WMS Mosaicos de satélite históricos de España | IGN | WMS 1.3.0 | `GET wms-satelites-historicos.idee.es/satelites-historicos?SERVICE=WMS&REQUEST=GetCapabil…` | capas tipos: teselas_sentinel2_espanna, SENTINEL.2026verano_432-1184... | PNG/JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `ogcproc-entidad-cercana` | Entidad más cercana (entidad_cercana) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/entidad_cercana/execution` | {"inputs":{"entidad":"...","x_punto":-3.70,"y_punto":40.41,"srid_punto":4326}} | GeoJSON | Ninguna (anónimo) | Baja | Alta | **DOCUMENTED** |
| `wmts-mapa-raster` | WMTS Cartografía ráster IGN (MTN25/MTN50, mapas de España) | IGN | WMTS 1.0.0 | `GET www.ign.es/wmts/mapa-raster?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=MTN&STY…` | LAYER: MTN, MTN_Fondo; TILEMATRIXSET: EPSG:25830, EPSG:4258, EPSG:4326, GoogleMapsCompatible, InspireCRS84Quad | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-mapa-raster` | WMS Cartografía ráster IGN | IGN | WMS 1.3.0 | `GET www.ign.es/wms-inspire/mapa-raster?SERVICE=WMS&REQUEST=GetCapabilities` | LAYERS: mtn_rasterizado, fondo | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wmts-primera-edicion` | WMTS Primera edición MTN50/MTN25 y minutas (1910-1970) | IGN | WMTS 1.0.0 | `GET www.ign.es/wmts/primera-edicion-mtn?SERVICE=WMTS&REQUEST=GetCapabilities` | capas: catastrones, mtn50-edicion1, mtn25-edicion1 | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-primera-edicion` | WMS Minutas MTN50 (catastrones) 1910-1970 | IGN | WMS 1.3.0 | `GET www.ign.es/wms/primera-edicion-mtn?SERVICE=WMS&REQUEST=GetCapabilities` | capas EnlaceMTN25, Enlace | PNG/JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wmts-planos` | WMTS Planos históricos de Madrid (1622-1960) | IGN | WMTS 1.0.0 | `GET www.ign.es/wmts/planos?SERVICE=WMTS&REQUEST=GetCapabilities` | capas: MancelliMadrid, Texeira, ChalmadrierMadrid...; TILEMATRIXSET: GoogleMapsCompatible | PNG/JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-minutas` | WMS Planimetrías de España (1870-1950) | IGN | WMS 1.3.0 | `GET www.ign.es/wms/minutas-cartograficas?SERVICE=WMS&REQUEST=GetCapabilities` | capa Minutas | PNG/JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-hojas-kilometricas` | WMS Hojas kilométricas de Madrid (1860) | IGN | WMS 1.3.0 | `GET www.ign.es/wms/hojas-kilometricas?SERVICE=WMS&REQUEST=GetCapabilities` | capas Parcelas_Catastrales, Parcelas_ED50 | PNG/JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-ign-base` | WMS Mapa base IGN (IGNBaseTodo etc.) | IGN | WMS 1.3.0 | `GET www.ign.es/wms-inspire/ign-base?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=IGNB…` | LAYERS: IGNBaseTodo, IGNBaseTodo-nofondo; GetFeatureInfo: no consultable (LayerNotQueryable) | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wmts-ign-base` | WMTS Mapa base IGN | IGN | WMTS 1.0.0 | `GET www.ign.es/wmts/ign-base?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=IGNBaseTod…` | capas IGNBase-gris, IGNBaseTodo-nofondo, IGNBaseOrto, IGNBaseTodo...; TILEMATRIXSET: EPSG:25828-25831, EPSG:4258 | PNG/JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `tms-ign-base` | TMS Mapa base IGN | IGN | TMS | `GET tms-ign-base.idee.es/1.0.0/IGNBaseTodo/13/4011/5114.jpeg` | z,x,-y | JPEG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `vt-mapabase` | Teselas vectoriales MVT mapa base | IGN | MVT (Mapbox Vector Tiles, MVT 2) | `GET vt-mapabase.idee.es/1.0.0/mapabase/14/8022/6158.pbf` | z,x,y (Web Mercator) | application/vnd.mapbox-vector-tile (PBF, gzip) | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `vt-btn` | Teselas vectoriales BTN (Base Topográfica Nacional) | IGN | MVT | `GET vt-btn.idee.es/1.0.0/btn/tile/14/6158/8022.pbf` | z, y, x (ojo: orden y/x en la URL) | PBF | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-cuadriculas` | WMS Cuadrículas cartográficas (MTN25/MTN50) | IGN | WMS 1.3.0 | `GET .../wms-inspire/cuadriculas?SERVICE=WMS&REQUEST=GetCapabilities` | capas cuadricula-mtn25-oficial, cuadricula-mtn25, cuadricula-mtn25-actual... | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |

### 3. Vectorial: límites, nomenclátor, hidrografía, transporte, usos del suelo

| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |
|---|---|---|---|---|---|---|---|---|---|---|
| `apifeat-ign` | API-Features IGN (límites, NGBE, poblaciones, vértices geodésicos) | IGN | OGC API - Features 1.0 (+ CRS, Queryables, Part 3) | `GET api-features.ign.es/collections/{collection}/items?bbox=...&limit=...&crs=...` | colecciones (11): administrativeboundary, administrativeunit, namedplace, nuc, opob, sin_toponomo, red_ergnss, red_nap, red_regente, red_roi, red_mareografos. Params: bbox, datetime, limit, offset, crs (EPSG 4258/4326/3857/3035/25828-25831/32628-32631/4080-4083 + CRS84), f=json\|jsonld\|html, propertyname; queryables y schema por colección; paginación con links rel=next | GeoJSON (application/json), JSON-LD, HTML; schema JSON (application/schema+json) | Ninguna (anónimo) | Baja | Muy alta | **VERIFIED** |
| `apifeat-idee` | API-Features SCNE (hidrografía, transporte, direcciones, ocupación del suelo SIOSE AR) | SCNE/IGN/CNIG | OGC API - Features 1.0 | `GET api-features.idee.es/collections/{collection}/items?bbox=...&limit=...` | 38 colecciones: address, roadlink/roadnode/roadservicearea, railwaynode/railwaystationnode..., aerodromenode..., cablewaylink, portarea, waterwaylink, markerpost (TN); hydronode, watercourselink, watercourselinksequence, watercourse, crossing, damorweir, drainagebasin, falls, ford, landwaterboundary, lock, riverbasin, shorelineconstruction, standingwater, wetland (HY); existinglandusedataset/objec | GeoJSON, JSON-LD, HTML | Ninguna (anónimo) | Baja | Muy alta | **VERIFIED** |
| `wfs-admin` | WFS Unidades administrativas | IGN | WFS 2.0.0 (GML 3.2) | `GET www.ign.es/wfs-inspire/unidades-administrativas?SERVICE=WFS&VERSION=2.0.0&REQUEST=Ge…` | TYPENAMES: au:AdministrativeBoundary, au:AdministrativeUnit; COUNT, BBOX, SRSNAME (EPSG:4258 por defecto; 4326/3857/3035/25828-31...), RESULTTYPE=hits | GML 3.2.1 (NO soporta GeoJSON: outputFormat=application/json -> HTTP 400 'not configured to handle the output/input format') | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wfs-ngbe` | WFS Nomenclátor Geográfico Básico de España | IGN | WFS 2.0.0 | `GET .../wfs-inspire/ngbe?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=gn:Named…` | TYPENAMES: gn:NamedPlace | GML (sin GeoJSON) | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-admin` | WMS Unidades administrativas | IGN | WMS 1.3.0 | `GET .../wms-inspire/unidades-administrativas?SERVICE=WMS&REQUEST=GetCapabilities` | capas AU.AdministrativeBoundary, LimitesAdministrativos, LimitesRojo/Gris | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-ngbe` | WMS Nomenclátor Geográfico Básico de España | IGN | WMS 1.3.0 | `GET .../wms-inspire/ngbe?SERVICE=WMS&REQUEST=GetCapabilities` | capa GN.GeographicalNames | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wfs-hidrografia` | WFS IGR Hidrografía | IGN | WFS 2.0.0 | `GET servicios.idee.es/wfs-inspire/hidrografia?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeatu…` | 15 TYPENAMES: hy-n:HydroNode, hy-n:WatercourseLink, hy-n:WatercourseLinkSequence, hy-p:Watercourse, hy-p:RiverBasin, hy-p:DrainageBasin, hy-p:StandingWater, hy-p:Wetland, hy-p:DamOrWeir, hy-p:Falls, hy-p:Ford, hy-p:LandWaterBoundary, hy-p:Lock, hy-p:Crossing, hy-p:ShorelineConstruction | GML | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wms-hidrografia` | WMS Hidrografía (IGR) | IGN | WMS 1.3.0 | `GET .../wms-inspire/hidrografia?SERVICE=WMS&REQUEST=GetCapabilities` | capas HY.PhysicalWaters.* | PNG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wfs-transportes` | WFS IGR Redes de transporte | IGN | WFS 2.0.0 | `GET .../wfs-inspire/transportes?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=t…` | 51 feature types (TN-A aeródromos, TN-C cables, TN-RA ferrocarril, TN-RO carreteras, TN-W puertos/navegables, net:NetworkConnection) | GML | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wms-transportes` | WMS Redes de transporte | IGN | WMS 1.3.0 | `GET .../wms-inspire/transportes?SERVICE=WMS&REQUEST=GetCapabilities` | capas TN.* | PNG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wfs-ocupacion-suelo` | WFS Ocupación del suelo (SIOSE / uso) | IGN | WFS 2.0.0 | `GET .../wfs-inspire/ocupacion-suelo?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAM…` | TYPENAMES: lcv:LandCoverDataset, lcv:LandCoverUnit, elu:ExistingLandUseDataSet, elu:ExistingLandUseObject | GML | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wms-ocupacion-suelo` | WMS Ocupación del suelo | IGN | WMS 1.3.0 | `GET .../wms-inspire/ocupacion-suelo?SERVICE=WMS&REQUEST=GetCapabilities` | capas LC.LandCoverSurfaces, LU.ExistingLandUse | PNG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wms-ocupacion-historico` | WMS Ocupación del suelo histórico (CORINE 2012/2018) | IGN | WMS 1.3.0 | `GET .../wms-inspire/ocupacion-suelo-historico?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&L…` | capas: corine2018, corine, usos-corine, corine2012 | PNG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wmts-ocupacion-suelo` | WMTS Ocupación del suelo | IGN | WMTS 1.0.0 | `GET .../wmts/ocupacion-suelo?SERVICE=WMTS&REQUEST=GetCapabilities` | capas LC.LandCoverSurfaces, LU.ExistingLandUse | PNG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `arcgis-siose` | ArcGIS REST SIOSE y CORINE Land Cover (Features) | IGN | ArcGIS REST (FeatureServer / MapServer) | `GET serviciosgis2.ign.es/servicios/rest/services/SIOSE/SIOSE_2014/FeatureServer/0/query?…` | servicios: CLC_1990/2000/2006/2012/2018, SIOSE_2005/2009/2011/2014, SIOSE_AR_2017 (+variantes _H); query params estándar ArcGIS: where, geometry, outFields, resultRecordCount, f=json\|geojson | JSON/GeoJSON ArcGIS | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wfs-cartociudad-dir` | WFS Direcciones de CartoCiudad | IGN/CartoCiudad | WFS 2.0.0 | `GET www.cartociudad.es/wfs-inspire/direcciones?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeat…` | TYPENAMES: ad:Address, ad:PostalDescriptor, ad:AdminUnitName, ad:ThoroughfareName | GML | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `wms-direcciones-ccpp` | WMS Direcciones y códigos postales | IGN/CartoCiudad | WMS 1.3.0 | `GET .../wms-inspire/direcciones-ccpp?SERVICE=WMS&REQUEST=GetCapabilities` | capas AD.Address, portalpk, codigo-postal | PNG | Ninguna (anónimo) | Baja | Alta | **VERIFIED** |
| `arcgis-poblaciones` | ArcGIS REST Poblaciones (núcleos, capitales de provincia) | IGN | ArcGIS REST | `GET serviciosgis2.ign.es/servicios/rest/services/Poblaciones/igr_poblaciones/FeatureServ…` | servicios: igr_poblaciones, igr_po_capProv (FeatureServer/MapServer), igr_po_nucleos_poblacion (MapServer), ServicioImpresionPO (GPServer) | ArcGIS JSON/GeoJSON | Ninguna (anónimo) | Media | Media | **VERIFIED** |

### 4. Coordenadas y geodesia

| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |
|---|---|---|---|---|---|---|---|---|---|---|
| `ogcproc-coordinatestransform` | Transformador de coordenadas (coordinatesTransform) | IDEE/IGN | OGC API - Processes 1.0 (especificación OGC WCTS) | `POST api-processes.idee.es/processes/coordinatesTransform/execution` | {"inputs":{"points":[x,y],"source":4326,"target":25830}}  (points como ARRAY numérico [x,y]) | JSON: {x, y} | Ninguna (anónimo) | Baja | Muy alta | **VERIFIED** |
| `ogcproc-coordinatestransformgml` | Transformador de coordenadas desde GML (coordinatesTransformGML) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/coordinatesTransformGML/execution` | {"inputs":{"url":"https://...gml \| text":"<gml>...","source":4326,"target":25830}} | XML/GML | Ninguna (anónimo) | Baja | Muy alta | **DOCUMENTED** |
| `ogcproc-unitconversion` | Conversor de unidades angulares (unitConversion) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/unitConversion/execution` | {"inputs":{"degrees":"40.41678","convertto":"dms"}}  (dms -> decimal: degrees+minutes+seconds) | JSON: {degrees,minutes,seconds} o decimal | Ninguna (anónimo) | Baja | Media | **VERIFIED** |
| `wfs-redes-geodesicas` | WFS Redes geodésicas | IGN | WFS 2.0.0 | `GET www.ign.es/wfs/redes-geodesicas?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAM…` | TYPENAMES: RED_ERGNSS, RED_NAP, RED_REGENTE, RED_ROI, RED_MAREOGRAFOS | GML | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `wms-redes-geodesicas` | WMS Redes geodésicas | IGN | WMS 1.3.0 | `GET .../wms-inspire/redes-geodesicas?SERVICE=WMS&REQUEST=GetCapabilities` | capas RED_ERGNSS, RED_NAP... | PNG/JPEG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `apifeat-redes` | API-Features: redes geodésicas (ERGNSS, REDNAP, REGENTE, ROI, mareógrafos) | IGN | OGC API - Features 1.0 | `GET api-features.ign.es/collections/{red}/items?bbox=...&limit=...` | colecciones red_ergnss, red_nap, red_regente, red_roi, red_mareografos; props ERGNSS: cod_iers, localizacion, latitud, longitud, alt_orto, altura_elipsoidal, huso, y_UTM... | GeoJSON | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `arcgis-signa-geodesia` | ArcGIS REST SignA (redes geodésicas, hidrografía, transporte, espacios protegidos) | IGN | ArcGIS REST (MapServer/FeatureServer) | `GET certiserviciosgis.ign.es/servicios/rest/services/signa/08_redes_geodesicas/FeatureSe…` | servicios 01..91 (unidades administrativas, redes transporte, construcciones, hidrografía, servicios/industria, espacios protegidos, orografía, redes geodésicas, otros); Folder Hidrografia y RT (FeatureServer igr_rt_viario), parques_nacionales, ADE (vacío) | ArcGIS JSON/GeoJSON | Ninguna (anónimo) | Media | Alta | **VERIFIED** |

### 5. Terremotos y volcanes

| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |
|---|---|---|---|---|---|---|---|---|---|---|
| `wms-geofisica` | WMS Información sísmica (terremotos 10/30/365 días, estaciones, peligrosidad) | IGN | WMS 1.3.0 (GeoServer) | `GET www.ign.es/wms-inspire/geofisica?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=geo…` | NOMBRES CON PREFIJO DE ESPACIO DE NOMBRES: geofisica:Ultimos10dias, geofisica:HazardArea2015.PGA475_p, geofisica:GE.Geophysics.seismologicalStation...; sin prefijo -> LayerNotDefined | PNG | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `arcgis-terremotos` | ArcGIS REST Terremotos históricos (catálogo IGN) | IGN | ArcGIS REST FeatureServer | `GET .../terremotos_historicos/FeatureServer/0/query?where=1%3D1&outFields=*&resultRecord…` | campos: evid, fecha, profundidad, magnitud, tipomagnitud, localizacion, intensidad, revisionlocalizacion, revisionintensidad, nameunit, ccaa, provincia; where/geometry/outFields/resultRecordCount/orderByFields | JSON/GeoJSON (spatialReference 3857) | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `ign-terremotos-html` | IGN últimos terremotos / catálogo (HTML Liferay) | IGN | HTTP/HTML (portlet Liferay) | `GET www.ign.es/web/ign/portal/ultimos-terremotos/-/ultimos-terremotos/get10dias (y get30…` | get10dias/get30dias/getAnio sin parámetros; searchTerremoto por formulario Liferay (formDate + campos) | HTML (tablas) | Ninguna (anónimo) | Media | Alta | **PARTIAL** |
| `wms-volcanologia` | WMS Red de Vigilancia Volcánica | IGN | WMS 1.3.0 | `GET wms-volcanologia.ign.es/volcanologia?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS…` | capas: sis, gps, ... (9 bloques Layer) | PNG | Ninguna (anónimo) | Baja | Baja | **VERIFIED** |

### 6. Catálogos de metadatos y descargas

| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |
|---|---|---|---|---|---|---|---|---|---|---|
| `csw-idee` | CSW Catálogo IDEE (metadatos INSPIRE, ISO 19139) | IDEE (IGN/CNIG) | OGC CSW 2.0.2 (GetCapabilities/GetRecords/GetRecordById) | `GET www.idee.es/csw-inspire-idee/srv/spa/csw?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetRecord…` | TYPENAMES=csw:Record, QUERY (texto libre), MAXRECORDS, ELEMENTSETNAME=summary\|full, RESULTTYPE=results\|hits, OUTPUTSCHEMA=http://www.isotc211.org/2005/gmd, ID (GetRecordById) | XML (ISO 19139 / CSW 2.0.2) | Ninguna (anónimo) | Media | Alta | **VERIFIED** |
| `csw-ign` | CSW del IGN (csw-inspire) | IGN | OGC CSW 2.0.2 | `GET www.ign.es/csw-inspire/srv/spa/csw?SERVICE=CSW&REQUEST=GetCapabilities&VERSION=2.0.2` | estándar CSW | XML | Ninguna (anónimo) | Media | Media | **BLOCKED** |
| `datos-gob-es` | API de datos.gob.es (catálogo nacional, incluye datasets IGN/CNIG) | Gobierno de España (datos.gob.es) | REST JSON (Linked Data API 0.2) | `GET datos.gob.es/apidata/catalog/dataset?_pageSize=2&_sort=title` | _pageSize, _sort, _page; (q no soportado en esta ruta: HTTP 400 'unknown shortname') | JSON (linked-data-api) | Ninguna (anónimo) | Media | Media | **PARTIAL** |
| `atom-ign` | ATOM de descarga IGN (NGBE, hidrografía, unidades administrativas) | IGN | INSPIRE ATOM (Atom/GeoRSS) | `GET www.ign.es/atom/ds.es.xml` | feed de datasets; entradas con enlace de descarga y georss | Atom XML (application/xml) | Ninguna (anónimo) | Alta | Alta | **VERIFIED** |
| `cnig-descargas-web` | Centro de Descargas CNIG (catálogo web y búsqueda) | CNIG | HTTP/HTML + endpoints AJAX | `GET /CentroDescargas/catalogo.do?Serie={LIDA2\|LIDA3\|MDT05} ; POST /CentroDescargas/archi…` | archivosSerie: numPagina, codAgr, codSerie, coordenadas, codComAutonoma, codProvincia, codIne, codTipoArchivo, numIdioma...; buscarContenido: palabraClave; catalogo.do?Serie= (solo LIDA2, LIDA3, MDT05 dieron 200; MTN50, PNOA, LIDA1 -> 404) | HTML (listados) / JSON (autocompletado) | Ninguna (anónimo) | Media | Media (listados) y nula (ficheros) | **PARTIAL** |
| `cnig-descarga-directa` | Descarga directa de ficheros del Centro de Descargas (preAutorizar/descargaDir) | CNIG | HTTP POST + reCAPTCHA v3 | `POST /preAutorizarDescarga {secuencial, recaptchaToken} -> GET /initDescargaDir?secuenci…` | secuencial (id de fichero), recaptchaToken (token v3 acción 'preautorizar_descarga', site key 6LeX3HAs...) | JSON + fichero | Ninguna (anónimo) | Bloqueada | Nula vía API | **BLOCKED** |

### 7. Otros servicios

| ID | Servicio | Organismo | Protocolo | Endpoint | Parámetros clave | Formato | Auth | Compl. | Utilidad | Estado |
|---|---|---|---|---|---|---|---|---|---|---|
| `cartociudad-geocoder` | CartoCiudad Geocoder REST (geocodificación directa e inversa) | IGN/CartoCiudad | REST/JSON | `GET www.cartociudad.es/geocoder/api/geocoder/candidates?q=Puerta%20del%20Sol%20Madrid \| …` | candidates: q (autocompletado, devuelve lista con id/province/muni/type/address); find: q, limit, type; reverseGeocode: lon, lat | JSON (lista o objeto con geom en WKT LINESTRING/POINT) | Ninguna (anónimo) | Baja | Muy alta | **VERIFIED** |
| `wps-cartociudad` | WPS CartoCiudad | IGN/CartoCiudad | WPS 1.0.0 | `GET ...?SERVICE=WPS&REQUEST=GetCapabilities&VERSION=1.0.0` | GetCapabilities / DescribeProcess / Execute | XML | Ninguna (anónimo) | Baja | Muy alta | **PARTIAL** |
| `ogcproc-radiacion-solar` | Radiación solar sobre edificios (radiacion_solar) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/radiacion_solar/execution` | {"inputs":{"entidad":"...","limite":n,"referencia_catastral":[],"codigo_ine":[],"radio":"...","percentil":0.5,"offset":0}} | GeoJSON + totales | Ninguna (anónimo) | Media | Media | **DOCUMENTED** |
| `ogcproc-bsq-fotogramas` | Búsqueda de fotogramas (bsq-fotogramas) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/bsq-fotogramas/execution` | {"inputs":{"fecha":"rango","geom":"...","formatogeom":"wkt\|geojson","completo":true}} o {"fotogramas":["id"]} | JSON con lista de fotogramas y orientación externa | Ninguna (anónimo) | Media | Baja | **DOCUMENTED** |
| `wms-camino-santiago` | WMS Camino de Santiago | IGN | WMS 1.3.0 | `GET .../wms-inspire/camino-santiago?SERVICE=WMS&REQUEST=GetCapabilities` | capas camino_frances (cs.frances, cs.amarillo, cs.azul...) y otros caminos | PNG | Ninguna (anónimo) | Baja | Baja | **VERIFIED** |
| `api-cnig-core` | API CNIG Core (visor REST/JS) | CNIG | REST + JavaScript | `GET componentes.cnig.es/api-core/doc/ (documentación); -` | parámetros de configuración del visor (WMC, WMS, WFS, KML) | HTML/JS | Ninguna (anónimo) | Media | Baja | **DOCUMENTED** |
| `ogcproc-echo` | Proceso echo (sanidad) | IDEE/IGN | OGC API - Processes 1.0 | `POST api-processes.idee.es/processes/echo/execution` | {"inputs":{"cadena":"texto"}} | JSON | Ninguna (anónimo) | Baja | Baja | **VERIFIED** |

## Notas de prueba por servicio

Formato: `id` — evidencia (fecha, HTTP, bytes, tiempos y rarezas).

### Elevación: altitud de puntos, perfiles y estadísticas (OGC API - Processes)

- **`ogcproc-getelevation`** (VERIFIED): 2026-12-15: HTTP 200, 145 B (1 punto) y 233 B (Multipoint 2 pts), ~0,9-1,1 s. POINT(-3.70379 40.41678) -> 648,090 m; segunda consulta 651,532 m. Acepta POINT aunque la doc del proceso diga MultiPoint/GeometryCollection. Proceso 'sync-execute': el POST devuelve el resultado directamente.
- **`ogcproc-elevationprofile`** (VERIFIED): 2026-12-15: HTTP 200, 1589 B con GEOMETRYCOLLECTION de 2 puntos, distance=200, withCoord, withDistances (~0,9 s). LINESTRING NO es válido: HTTP 200 con cuerpo {'code':'InvalidParameterValue','description':'Error updating job'}. Los puntos intermedios se interpolan cada ~200 m reales.
- **`ogcproc-bufferelevation`** (VERIFIED): 2026-12-15: HTTP 200, 16275 B, ~1,1 s. Buffer de 500 m con min 634,81 / max 663,72 / avg 652,68 / std 5,17 m.
- **`ogcproc-simplifiedstatistics`** (VERIFIED): 2026-12-15: HTTP 200, 195 B, ~1,2 s. bbox Madrid -> min 625,52 / max 662,97 / avg 646,43 / std 7,38.

### Modelos digitales del terreno (MDT) y pendientes

- **`wcs-mdt`** (VERIFIED): 2026-12-15: GetCapabilities HTTP 200, 12162 B (5 coberturas). GetCoverage 300x300 m a 5 m -> HTTP 200, 7656 B, 62 ms, TIFF válido (cabecera II*).
- **`wcs-pendientes`** (VERIFIED): 2026-12-15: GetCapabilities 200, 7988 B (1 cobertura: mdp05). El patrón GetCoverage con COVERAGEID/SUBSET/FORMAT está verificado en los WCS hermanos wcs-mdt y wcs-mds; aquí no se ejecutó.
- **`wcsmdt-describe`** (VERIFIED): 2026-12-15: incluido en el flujo GetCapabilities/GetCoverage de wcs-mdt (mismo host); extensiones / wcs-mds DescribeCoverage 200, 2510 B.
- **`apicov-mdt`** (PARTIAL): 2026-12-15: landing 200 2801 B; /collections 200 138705 B (26 colecciones); /conformance 200 1095 B. La descarga falla: coverage?bbox=...&f=COG -> HTTP 500 (265 B HTML); coverage?f=json sin subset -> HTTP 500 {'code':'NoApplicableCode','description':'Coverage request is too large...'}; subset=Lat(a:b)&subset=Long(c:d)&f=COG -> la conexión se cierra sin respuesta (RemoteDisconnected). Metadatos y collecciones sí utilizables.
- **`wmts-mdt`** (PARTIAL): 2026-12-15: GetCapabilities 200, 101451 B. GetTile con LAYER=Elevaciones -> HTTP 400 {'code':'InvalidParameterValue','locator':'LAYER','text':'LAYER Elevaciones is not known'} (el nombre 'Elevaciones' era un style, no un layer). Nombres válidos de capa: EL.ElevationGridCoverage y Relieve.
- **`wms-mdt`** (VERIFIED): 2026-12-15: GetCapabilities 200, 24617 B. GetMap 256x256 -> HTTP 200, 4053 B, 58 ms.
- **`xyz-mdt`** (VERIFIED): 2026-12-15: HTTP 200, 168178 B, 86 ms, PNG 512x512 (terrain-RGB; el documento oficial lo enlaza como xyz-mdt.idee.es).
- **`apiprocess-stats`** (VERIFIED): 2026-12-15: /processes 200, 29745 B (11 procesos); /jobs 200, 425 B (lista vacía).
- **`tms-relieve`** (DOCUMENTED): URL oficial en la página IDE del IGN (2026-12-15); no se pidió tesela.

### Modelos digitales de superficies (MDS)

- **`wcs-mds`** (VERIFIED): 2026-12-15: GetCapabilities 200, 8702 B. DescribeCoverage mds05 200, 2510 B. GetCoverage 200x200 m -> HTTP 200, 3656 B, 201 ms.

### LiDAR PNOA (nubes de puntos y MDS LiDAR)

- **`cnig-lidar`** (PARTIAL): 2026-12-15: página 200, 229529 B (8 s); POST archivosSerie (LIDA3) 200, 164052 B, 20 filas/página (545.128 ficheros, dice la página); detalleArchivo?sec=9071136 200, 71490 B (MDT/LAZ 5 m, COG, 21,68 MB). La descarga real está bloqueada: preAutorizarDescarga e initDescargaDir -> HTTP 403 (nginx) sin token; el flujo web exige reCAPTCHA (grecaptcha.execute action 'preautorizar_descarga') y luego descargaDir. buscarContenido?palabraClave=LiDAR -> 200 JSON autocompletado (438 B).
- **`wmts-lidar`** (VERIFIED): 2026-12-15: GetCapabilities 200, 54846 B; GetTile 200, 161735 B, 106 ms.
- **`pnoa-lidar-doc`** (DOCUMENTED): Página oficial de productos LiDAR (LAZ, MDS, MDT). No existe WFS/WCS de nubes de puntos: el acceso a LAZ es por Centro de Descargas (reCAPTCHA) o por ATOM/descarga directa de series; ver cnig-lidar.

### Ortofotos y fotografía aérea

- **`wms-pnoa-ma`** (VERIFIED): 2026-12-15: GetCapabilities 200, 27902 B; GetMap 256x256 200, 22185 B, 243 ms (JPEG).
- **`wms-pnoa-historico`** (VERIFIED): 2026-12-15: GetCapabilities 200, 117321 B. No se probó GetMap de esta capa (misma mecánica GeoServer que pnoa-ma).
- **`wms-pnoa-provisionales`** (VERIFIED): 2026-12-15: GetCapabilities 200, 31549 B.
- **`wmts-pnoa-ma`** (VERIFIED): 2026-12-15: GetCapabilities 200, 116001 B; GetTile z13/4011/3079 200, 16620 B, 37 ms.
- **`tms-pnoa-ma`** (VERIFIED): 2026-12-15: HTTP 200, 16620 B, 73 ms (idéntico al tile WMTS homólogo).
- **`wms-fototeca`** (VERIFIED): 2026-12-15: GetCapabilities 200, 214140 B (3 bloques Layer).
- **`wms-satelites-historicos`** (VERIFIED): 2026-12-15: GetCapabilities 200, 271129 B (7 bloques Layer).

### Cartografía topográfica (MTN25/MTN50), mapas base, históricos y teselas

- **`ogcproc-entidad-cercana`** (DOCUMENTED): Proceso documentado (HTTP 200, 4190 B, 2026-12-15); no ejecutado.
- **`wmts-mapa-raster`** (VERIFIED): 2026-12-15: GetCapabilities 200, 100102 B. Tiles de esta capa no probados individualmente (misma plataforma que ign-base y pnoa-ma, tiles verificados). Resolución: 1/25.000 y 1/50.000 rasterizados.
- **`wms-mapa-raster`** (VERIFIED): 2026-12-15: GetCapabilities 200, 22710 B.
- **`wmts-primera-edicion`** (VERIFIED): 2026-12-15: GetCapabilities 200, 96787 B.
- **`wms-primera-edicion`** (VERIFIED): 2026-12-15: GetCapabilities 200, 13739 B.
- **`wmts-planos`** (VERIFIED): 2026-12-15: GetCapabilities 200, 79191 B.
- **`wms-minutas`** (VERIFIED): 2026-12-15: GetCapabilities 200, 11709 B.
- **`wms-hojas-kilometricas`** (VERIFIED): 2026-12-15: GetCapabilities 200, 25496 B.
- **`wms-ign-base`** (VERIFIED): 2026-12-15: GetCapabilities 200 32315 B; GetMap 256x256 200 96881 B (2,7 s); GetFeatureInfo 200 pero ServiceException LayerNotQueryable (484 B).
- **`wmts-ign-base`** (VERIFIED): 2026-12-15: GetCapabilities 200 150325 B; GetTile (EPSG:25830, 12/1538/2168) 200 662 B (tile urbano pequeño).
- **`tms-ign-base`** (VERIFIED): 2026-12-15: HTTP 200 14109 B, 79 ms. Variantes: IGNBaseGris, IGNBaseOrto, IGNBaseSimplificado, IGNBaseTodo.
- **`vt-mapabase`** (VERIFIED): 2026-12-15: HTTP 200 126462 B, 211 ms; capas internas visibles en el PBF: altimetria_lin, curva_nivel, etc.
- **`vt-btn`** (VERIFIED): 2026-12-15: HTTP 200 22429 B, 50 ms.
- **`wms-cuadriculas`** (VERIFIED): 2026-12-15: GetCapabilities 200 45762 B (4 bloques Layer). Útil para localizar hojas MTN25/MTN50.

### Límites administrativos, nomenclátor geográfico, poblaciones y vectores

- **`apifeat-ign`** (VERIFIED): 2026-12-15: landing 200 3140 B; /conformance 200 1234 B; /collections 200 75871 B; /openapi 200 203012 B (62 paths). administrativeunit/items?bbox=Madrid&limit=2 200 (geometrías grandes, >400 KB); ?limit=1 71351 B, numberMatched/Returned y link next presentes; nuc?limit=1 101966 B; namedplace bbox 2558 B (etiqueta 'Sol', tipo Barrio); red_ergnss?limit=1 2574 B; administrativeunit/queryables 1226 B. /processes y /jobs existen pero vacíos (200). limit=100000 no da error (lectura cortada a 3 MB, 53 s): no usar límites altos. CRS 25830 aceptado (nuc con crs=.../25830 200).
- **`apifeat-idee`** (VERIFIED): 2026-12-15: landing 200 3223 B; /collections 200 271094 B (38); /conformance 200 1234 B. address/items bbox Madrid 200 3413 B (13 s: consulta pesada); roadlink 200 3812 B; watercourse 200 27542 B (Río Manzanares); landcoverunit 200 2863 B. queryables address 1886 B.
- **`wfs-admin`** (VERIFIED): 2026-12-15: GetCapabilities 200 32092 B; GetFeature GML 200 (sin outputFormat; 529 B fueron solo el error con format=json).
- **`wfs-ngbe`** (VERIFIED): 2026-12-15: GetCapabilities 200 29919 B; 1 feature type (gn:NamedPlace).
- **`wms-admin`** (VERIFIED): 2026-12-15: GetCapabilities 200 40165 B.
- **`wms-ngbe`** (VERIFIED): 2026-12-15: GetCapabilities 200 15153 B.

### Hidrografía (IGR)

- **`wfs-hidrografia`** (VERIFIED): 2026-12-15: GetCapabilities 200 55903 B; GetFeature con outputFormat=application/json -> 400 (solo GML). api-features.idee.es ofrece los mismos objetos en GeoJSON.
- **`wms-hidrografia`** (VERIFIED): 2026-12-15: GetCapabilities 200 49135 B.

### Redes de transporte (IGR)

- **`wfs-transportes`** (VERIFIED): 2026-12-15: GetCapabilities 200 126164 B; GetFeature con application/json -> 400 (solo GML).
- **`wms-transportes`** (VERIFIED): 2026-12-15: GetCapabilities 200 62051 B.

### Usos y coberturas del suelo (SIOSE, CORINE)

- **`wfs-ocupacion-suelo`** (VERIFIED): 2026-12-15: GetCapabilities 200 35101 B.
- **`wms-ocupacion-suelo`** (VERIFIED): 2026-12-15: GetCapabilities 200 21712 B.
- **`wms-ocupacion-historico`** (VERIFIED): 2026-12-15: GetCapabilities 200 63714 B; GetMap corine2018 Madrid 200 1322 B.
- **`wmts-ocupacion-suelo`** (VERIFIED): 2026-12-15: GetCapabilities 200 73878 B.
- **`arcgis-siose`** (VERIFIED): 2026-12-15: /services 200 110 B (folders Hosted, Poblaciones, RedSismica, RT, SIOSE, Utilities); SIOSE folder 200 con 31 servicios; query en RedSismica/terremotos_historicos 200 2097 B (2 registros). SIOSE/CLC: capacidades enumeradas, no se lanzó query (misma API).

### Direcciones y códigos postales

- **`wfs-cartociudad-dir`** (VERIFIED): 2026-12-15: GetCapabilities 200 36884 B (4 feature types).
- **`wms-direcciones-ccpp`** (VERIFIED): 2026-12-15: GetCapabilities 200 18759 B.

### Poblaciones (ArcGIS REST)

- **`arcgis-poblaciones`** (VERIFIED): 2026-12-15: folder 200 con 6 servicios; no se lanzó query (misma mecánica que RedSismica, query verificada). Alternativa: api-features.ign.es/collections/nuc, opob.

### Geodesia y redes de referencia

- **`wfs-redes-geodesicas`** (VERIFIED): 2026-12-15: GetCapabilities 200 32432 B (5 feature types).
- **`wms-redes-geodesicas`** (VERIFIED): 2026-12-15: GetCapabilities 200 29228 B.
- **`apifeat-redes`** (VERIFIED): 2026-12-15: red_ergnss/items?limit=1 200 2574 B (estación Alcañices, cod_iers 19306M001, alt_orto 814,829).
- **`arcgis-signa-geodesia`** (VERIFIED): 2026-12-15: raíz 200 242 B; signa folder 200 1366 B; 08_redes_geodesicas FeatureServer 200 4705 B.

### Transformación de coordenadas y unidades

- **`ogcproc-coordinatestransform`** (VERIFIED): 2026-12-15: HTTP 200, 58 B, ~46 ms. 4326->25830: [-3.70379,40.41678] -> x=440291,29 y=4474255,16. 25830->4326: [440630,4474900] -> x=-3.69986 y=40.42261. OJO: 'points' como string ('-3.70379,40.41678') o array de arrays devuelve HTTP 200 con cuerpo de error {'code':'InvalidParameterValue'}. Un solo punto por petición.
- **`ogcproc-coordinatestransformgml`** (DOCUMENTED): Proceso publicado en /processes (HTTP 200 en la descripción, 5082 B, 2026-12-15); no se ejecutó ninguna transformación GML.
- **`ogcproc-unitconversion`** (VERIFIED): 2026-12-15: HTTP 200, 62 B, ~42 ms. 40,41678 -> 40° 25' 0,408''.

### Terremotos y sismología

- **`wms-geofisica`** (VERIFIED): 2026-12-15: GetCapabilities 200 53286 B; GetMap geofisica:Ultimos10dias 200 PNG; GetMap sin prefijo -> ServiceException LayerNotDefined; GetFeatureInfo -> LayerNotQueryable.
- **`arcgis-terremotos`** (VERIFIED): 2026-12-15: service 200 3403 B; layer 0 200 8520 B; query 200 2097 B (2 registros). Único API JSON verificado de terremotos.
- **`ign-terremotos-html`** (PARTIAL): 2026-12-15: get10dias/get30dias/getAnio 200 text/html (páginas completas, no JSON), ~100 KB. El POST del catálogo devolvió la página del portlet sin filtrar (sin _IGNSIS..._formDate). Integración frágil; usar ArcGIS FeatureServer o el WMS.

### Vigilancia volcánica

- **`wms-volcanologia`** (VERIFIED): 2026-12-15: GetCapabilities 200 77337 B; GetMap gps Canarias 200 1313 B.

### Catálogos de metadatos (CSW) y catálogos nacionales

- **`csw-idee`** (VERIFIED): 2026-12-15: GetCapabilities 200 18897 B (207 ms); GetRecords 200 3157 B (187 ms); GetRecords QUERY=LiDAR 200; GetRecordById spaignMDT05 200 46339 B; también sirve metadatos de las APIs (spaignapi_features_ign, spaignwcs_mdt...).
- **`csw-ign`** (BLOCKED): 2026-12-15: HTTP 520 (respuesta vacía de Cloudflare/CDN), 51 ms. Usar el CSW de IDEE como alternativa.
- **`datos-gob-es`** (PARTIAL): 2026-12-15: /api 200 14 B {'version':1}; /apidata/catalog/dataset?_pageSize=2&_sort=title 200; ?q=IGN -> HTTP 400. Hallazgo: dataset 'e0dat0002' describe la API-Features del IGN.

### Centro de Descargas del CNIG y ATOM

- **`atom-ign`** (VERIFIED): 2026-12-15: HTTP 200, 19662 B, 18 ms. Descarga directa por enlaces del feed (sin reCAPTCHA para estos conjuntos).
- **`cnig-descargas-web`** (PARTIAL): 2026-12-15: home 200; /servicios-web 200 52535 B; catalogo.do?Serie=MDT05 200 226544 B; ?Serie=LIDA3 200 229449 B (8,5 s); ?Serie=LIDA2 200 238385 B; detalleArchivo?sec=9071136 200 71490 B. POST archivosSerie 200 HTML 164052 B (20 filas/pág.); GET archivosSerie -> 403. buscarContenido 200 JSON (438 B, 'lidar 1ª cobertura...'). Aquí no hubo bloqueo por IP (a diferencia de trabajos previos).
- **`cnig-descarga-directa`** (BLOCKED): 2026-12-15: preAutorizarDescarga sin token -> HTTP 403 (nginx 1.31.10); initDescargaDir -> HTTP 403. El flujo exige reCAPTCHA de Google y no se intentó eludirlo. checkFile?secuencial=9071136 -> 200 JSON con campos null. Para agentes: usar ATOM, WMS/WMTS/WCS, API-Coverages o api-features; no hay descarga programática de LAZ/MTN sin CAPTCHA.

### Geocodificación (CartoCiudad)

- **`cartociudad-geocoder`** (VERIFIED): 2026-12-15: candidates 200 2841 B; find 200 1938 B (PUERTA DEL SOL, geometría WKT); reverseGeocode lon/lat 200 508 B (portal, CP 28012); reverseGeocode con 'coordinate=' -> HTTP 204 sin cuerpo. Sin clave. ~50-255 ms.
- **`wps-cartociudad`** (PARTIAL): 2026-12-15: GetCapabilities 200 4507 B; DescribeProcess IDENTIFIER=municipio -> 400 'Algorithm does not exist'. Los identificadores de proceso deben leerse del capabilities.

### Radiación solar sobre edificios

- **`ogcproc-radiacion-solar`** (DOCUMENTED): Proceso y colección publicados (HTTP 200 en descripciones; colección /collections 5197 B). No ejecutado (requiere entidad y límite).

### Fotogrametría (búsqueda de fotogramas)

- **`ogcproc-bsq-fotogramas`** (DOCUMENTED): Proceso documentado en /processes (HTTP 200, 6452 B, 2026-12-15); no ejecutado.

### Rutas y ocio (Camino de Santiago)

- **`wms-camino-santiago`** (VERIFIED): 2026-12-15: GetCapabilities 200 63571 B.

### Visores y componentes (API CNIG Core)

- **`api-cnig-core`** (DOCUMENTED): 2026-12-15: página de documentación 200. Pensada para incrustar visores, no para consulta de datos; baja utilidad para agentes.

### Procesos de servicio (echo)

- **`ogcproc-echo`** (VERIFIED): 2026-12-15: HTTP 200, 35 B, 43 ms.

## Resumen de pruebas HTTP (evidencia cruda)

### Puntos de entrada (2026-12-15)

| URL | HTTP | Bytes | Content-Type |
|---|---|---|---|
| https://api-processes.idee.es | 200 | 2274 | application/json |
| https://api-processes.idee.es/conformance | 200 | 769 | application/json |
| https://api-processes.idee.es/collections | 200 | 5197 | application/json |
| https://api-processes.idee.es/processes | 200 | 29745 | application/json |
| https://api-processes.idee.es/openapi | 200 | 20001 | application/vnd.oai.openapi+json (lectura truncada) |
| https://api-features.ign.es | 200 | 3140 | application/json |
| https://api-features.ign.es/conformance | 200 | 1234 | application/json |
| https://api-features.ign.es/collections | 200 | 75871 | application/json |
| https://api-features.ign.es/openapi | 200 | 203012 | openapi+json |
| https://api-maps.ign.es | 200 | 3034 | application/json |
| https://api-maps.ign.es/conformance | 200 | 524 | application/json |
| https://api-maps.ign.es/collections | 200 | 13430 | application/json |
| https://api-maps.ign.es/openapi | 200 | 36445 | openapi+json |
| https://api-features.idee.es/collections | 200 | 271094 | application/json |
| https://api-maps.idee.es/collections | 200 | 45487 | application/json |
| https://api-coverages.idee.es | 200 | 2801 | application/json |
| https://api-coverages.idee.es/collections | 200 | 138705 | application/json |
| https://api-coverages.idee.es/collections/EL.ElevationGridCoverage_4258_5_PB/coverage?bbox=...&f=COG | 500 | 265 | text/html |
| https://centrodedescargas.cnig.es | 200 | 39380 | text/html |
| https://centrodedescargas.cnig.es/CentroDescargas/servicios-web | 200 | 52535 | text/html |
| https://centrodedescargas.cnig.es/CentroDescargas/preAutorizarDescarga (POST sin token) | 403 | 154 | text/html |
| https://www.idee.es | 200 | 20001 | text/html (lectura truncada) |
| https://www.idee.es/csw-inspire-idee/srv/spa/csw?REQUEST=GetCapabilities | 200 | 18897 | application/xml |
| https://www.ign.es/atom/ds.es.xml | 200 | 19662 | application/xml |
| https://www.ign.es/csw-inspire/srv/spa/csw?REQUEST=GetCapabilities | 520 | 0 | - |
| https://datos.gob.es/api | 200 | 14 | application/json |
| https://datos.gob.es/apidata/catalog/dataset?_pageSize=2&_sort=title | 200 | 800 | application/json |

### GetCapabilities (todos HTTP 200, 2026-12-15)

| Familia | Servicio | HTTP | Bytes | Título |
|---|---|---|---|---|
| WMS | https://www.ign.es/wms-inspire/ign-base | 200 | 32315 | Mapa Base de España |
| WMS | https://servicios.idee.es/wms-inspire/mdt | 200 | 24617 | Modelo Digital de Terreno de España |
| WMS | https://servicios.idee.es/wms-inspire/hidrografia | 200 | 49135 | Hidrografía de España de Aguas Físicas y del Modelo de Red |
| WMS | https://servicios.idee.es/wms-inspire/transportes | 200 | 62051 | Redes de transporte de España |
| WMS | https://servicios.idee.es/wms-inspire/ocupacion-suelo | 200 | 21712 | Ocupación de suelo de España |
| WMS | https://servicios.idee.es/wms-inspire/ocupacion-suelo-historico | 200 | 63714 | Ocupación de suelo histórico de España |
| WMS | https://www.ign.es/wms-inspire/pnoa-ma | 200 | 27902 | Ortoimágenes de España (satélite Sentinel2 y ortofotos del PNOA máxima actualidad y ortoimágenes verdaderas núcleos urba |
| WMS | https://www.ign.es/wms/pnoa-historico | 200 | 117321 | Ortofotos históricas de España y PNOA anual |
| WMS | https://wms-pnoa.idee.es/pnoa-provisionales | 200 | 31549 | WMS de ortofotos expeditas y rápidas (provisionales) del PNOA de España |
| WMS | https://www.ign.es/wms-inspire/ngbe | 200 | 15153 | Nomenclátor Geográfico Básico de España |
| WMS | https://www.ign.es/wms-inspire/unidades-administrativas | 200 | 40165 | Unidades administrativas de España |
| WMS | https://www.ign.es/wms-inspire/redes-geodesicas | 200 | 29228 | Redes Geodésicas del IGN de España |
| WMS | https://www.ign.es/wms-inspire/mapa-raster | 200 | 22710 | Cartografía Ráster de España del IGN |
| WMS | https://www.ign.es/wms-inspire/cuadriculas | 200 | 45762 | Cuadrículas cartográficas de España del IGN |
| WMS | https://www.ign.es/wms-inspire/camino-santiago | 200 | 63571 | Camino de Santiago |
| WMS | https://www.ign.es/wms-inspire/geofisica | 200 | 53286 | Información sísmica de España del IGN |
| WMS | https://www.ign.es/wms/minutas-cartograficas | 200 | 11709 | Planimetrías de España(1870-1950) |
| WMS | https://www.ign.es/wms/hojas-kilometricas | 200 | 25496 | Hojas Kilométricas 1860 de Madrid |
| WMS | https://www.ign.es/wms/primera-edicion-mtn | 200 | 13739 | Minutas del Mapa Topográfico Nacional 1:50.000 (catastrones) 1910-1970 |
| WMS | https://wms-fototeca.idee.es/fototeca | 200 | 214140 | Fototeca digital del CNIG |
| WMS | https://wms-pendientes.idee.es/pendientes | 200 | 11446 | WMS de Pendientes de España |
| WMS | https://wms-satelites-historicos.idee.es/satelites-historicos | 200 | 271129 | Mosaicos de Satélite históricos de España |
| WMS | https://wms-volcanologia.ign.es/volcanologia | 200 | 77337 | Red de Vigilancia Volcánica del IGN |
| WMS | https://www.cartociudad.es/wms-inspire/direcciones-ccpp | 200 | 18759 | Direcciones y códigos postales de España |
| WFS | https://www.ign.es/wfs-inspire/ngbe | 200 | 29919 | Nomenclátor Geográfico Básico de España |
| WFS | https://www.ign.es/wfs-inspire/unidades-administrativas | 200 | 32115 | Unidades administrativas de España |
| WFS | https://www.ign.es/wfs/redes-geodesicas | 200 | 32432 | Redes Geodésicas del IGN de España |
| WFS | https://servicios.idee.es/wfs-inspire/hidrografia | 200 | 55903 | Hidrografía de España de Aguas Físicas y del Modelo de Red |
| WFS | https://servicios.idee.es/wfs-inspire/transportes | 200 | 126164 | Redes de transporte de España |
| WFS | https://servicios.idee.es/wfs-inspire/ocupacion-suelo | 200 | 35101 | Ocupación de suelo de España |
| WFS | https://www.cartociudad.es/wfs-inspire/direcciones | 200 | 36884 | Direcciones |
| WCS | https://servicios.idee.es/wcs-inspire/mdt | 200 | 12162 | Modelos Digitales del Terreno de España |
| WCS | https://wcs-mds.idee.es/mds | 200 | 8702 | Modelo Digital de Superficies de España |
| WCS | https://wcs-pendientes.idee.es/pendientes | 200 | 7988 | Modelo Digital de Pendientes de España |
| WMTS | https://www.ign.es/wmts/ign-base | 200 | 150325 | Mapa Base de España |
| WMTS | https://www.ign.es/wmts/mapa-raster | 200 | 100102 | Cartografía Ráster de España del IGN |
| WMTS | https://servicios.idee.es/wmts/mdt | 200 | 101451 | Modelo Digital de Terreno de España |
| WMTS | https://servicios.idee.es/wmts/ocupacion-suelo | 200 | 73878 | Ocupación de suelo de España |
| WMTS | https://www.ign.es/wmts/pnoa-ma | 200 | 116001 | Ortoimágenes de España (satélite Sentinel2 y ortofotos del PNOA máxima actualidad y ortoimágenes verdaderas núcleos urba |
| WMTS | https://www.ign.es/wmts/minutas-cartograficas | 200 | 33712 | Planimetrías de España(1870-1950) |
| WMTS | https://www.ign.es/wmts/planos | 200 | 79191 | Planos históricos de Madrid (1622-1960) |
| WMTS | https://www.ign.es/wmts/primera-edicion-mtn | 200 | 96787 | Primera edición del MTN50, MTN25 y Minutas MTN50 (catastrones) (1910-1970) de España |
| WMTS | https://wmts-mapa-lidar.idee.es/lidar | 200 | 54846 | Modelo Digital de Superficies LiDAR de España |

### Peticiones de datos

| Prueba | HTTP | Bytes | Tiempo | Content-Type |
|---|---|---|---|---|
| WMS GetMap IGNBase | 200 | 96881 | 2701 ms | image/png |
| WMS GetMap PNOA-MA | 200 | 22185 | 243 ms | image/jpeg |
| WMS GetMap MDT | 200 | 4053 | 58 ms | image/png |
| WMS GetMap corine | 200 | 1322 | 304 ms | image/png |
| WMS GetFeatureInfo | 200 | 484 | 70 ms | text/xml;charset=UTF-8 |
| WMTS GetTile ign-base EPSG:25830 | 200 | 662 | 598 ms | image/png |
| WMTS GetTile pnoa-ma EPSG:3857 | 200 | 16620 | 37 ms | image/jpeg |
| WMTS GetTile mdt | 400 | 454 | 42 ms | text/xml |
| WFS GetFeature AU | 400 | 529 | 74 ms | application/xml;charset=UTF-8 |
| WFS GetFeature NGBE | 400 | 529 | 54 ms | application/xml;charset=UTF-8 |
| WFS GetFeature Hidro | 400 | 529 | 41 ms | application/xml;charset=UTF-8 |
| WFS GetFeature carreteras | 400 | 529 | 38 ms | application/xml;charset=UTF-8 |
| WCS GetCoverage MDT | 200 | 7656 | 62 ms | image/tiff |
| WCS GetCapabilities MDS | 200 | 2510 | 38 ms | text/xml; charset=UTF-8 |
| TMS pnoa-ma | 200 | 16620 | 73 ms | image/jpeg |
| TMS ign-base | 200 | 14109 | 79 ms | image/jpeg |
| XYZ mdt | 200 | 168178 | 86 ms | image/png |
| VT mapabase | 200 | 126462 | 211 ms | binary/octet-stream |
| VT btn | 200 | 22429 | 50 ms | None |
| CSW GetCapabilities | 200 | 18897 | 207 ms | application/xml;charset=UTF-8 |
| CSW GetRecords | 200 | 3157 | 187 ms | application/xml;charset=UTF-8 |
| ATOM ds.es.xml | 200 | 19662 | 18 ms | application/xml |
| WPS CartoCiudad caps | 200 | 4507 | 39 ms | text/xml |
| CartoCiudad candidates | 200 | 2841 | 255 ms | application/json |
| CartoCiudad find | 200 | 1938 | 259 ms | application/json |
| CartoCiudad reverse lon/lat | 200 | 508 | 50 ms | application/json |
| CartoCiudad reverse coordinate | 204 | 0 | 47 ms | application/json |
| CSW IGN capabilities | 520 | 0 | 51 ms | None |
| CSW IDEE GetRecordById | 200 | 46339 | 102 ms | application/xml;charset=UTF-8 |
| WMTS lidar tile | 200 | 161735 | 106 ms | image/png |
| WCS MDS GetCoverage | 200 | 3656 | 201 ms | image/tiff |
| WMS volcanes GetMap | 200 | 1313 | 61 ms | image/png |
| WMS geofisica GetMap | 200 | 436 | 36 ms | text/xml;charset=UTF-8 |
| ATOM entry | 200 | 19662 | 21 ms | application/xml |
| WPS DescribeProcess | 400 | 0 | 38 ms | None |

## Límites, cuotas y autenticación (lo observado)

- **Autenticación**: ninguna de las APIs OGC, WMS/WFS/WCS/WMTS, CSW, ATOM, ArcGIS REST ni CartoCiudad pidió clave. Solo el Centro de Descargas exige interacción humana (reCAPTCHA v3) para bajar ficheros.
- **Cuotas/cabeceras**: no se observaron `X-RateLimit-*` ni `Retry-After`. Sí `cf-cache-status: HIT` en `www.ign.es` (Cloudflare) y `Cache-Control: public, max-age=14400` en WFS.
- **Paginación**: en API-Features siempre `numberMatched`, `numberReturned` y `links` con `rel=next/prev`; `limit` alto (100.000) se acepta sin error pero tarda 53 s y devuelve >3 MB: usar `limit<=100` y paginar. En ArcGIS REST: `resultRecordCount`, `resultOffset`, `where`, `geometry`, `outFields`, `f=json|geojson`.
- **Tamaños de respuesta**: `administrativeunit` con polígonos municipales devuelve decenas de KB por feature (Madrid 71 KB); `nuc?limit=1` 102 KB; `address` de Madrid 13 s (3413 B, 2 registros). Conviene `propertyname`/`outFields`.
- **Errores lógicos con HTTP 200** en `api-processes` (`InvalidParameterValue` en el cuerpo) — la CLI debe inspeccionar el cuerpo.

## Recomendación de implementación para `ign-cli` (ordenado por valor/coste)

1. `elevation` / `profile` / `stats` / `transform` sobre `api-processes.idee.es` (JSON, síncrono, sin auth). Incluir unidad de pruebas para `points` array y `GEOMETRYCOLLECTION`.
2. `search`/`get` vectorial sobre `api-features.ign.es` y `api-features.idee.es` (`bbox`, `limit`, `crs`, paginación).
3. `tile` sobre WMTS/TMS/XYZ y `map` sobre API-Maps (`f=png` obligatorio).
4. `geocode` sobre CartoCiudad (`candidates`/`find`/`reverseGeocode`).
5. `raster`/`mod` sobre WCS MDT/MDS (GeoTIFF con `SUBSET`).
6. `catalog` sobre CSW IDEE y ATOM; `earthquakes` sobre ArcGIS FeatureServer; `download` solo ATOM (avisar que CNIG exige CAPTCHA).
7. `layers`/`describe` con nombre de capa correcto (WMS pueden necesitar prefijo de namespace).

## Limitaciones del entorno

- `centrodedescargas.cnig.es` respondió con normalidad en esta máquina; no se reprodujo el bloqueo por IP de trabajos previos.
- `www.ign.es/csw-inspire/...` devuelve 520 (CDN), no 403.
- Las pruebas de `elevationProfile` y GeoServer se hicieron con el bbox de Madrid (huso 30) para que los resultados sean comparables.
- No se han hecho descargas masivas, ni se ha intentado resolver ni eludir reCAPTCHA, ni se han usado credenciales.

## Reproducción

```
cd /home/ubuntu/workspace/proyectos/ign-cli
python3 probes/api_01_entrypoints.py
python3 probes/api_02_collections.py
python3 probes/api_03_landing_openapi.py
python3 probes/api_04_processes.py
python3 probes/api_05_execute_processes.py
python3 probes/api_06_variants.py
python3 probes/api_07_coordtransform_array.py
python3 probes/api_08_scne_apis.py
python3 probes/api_09_ogcapi_queries.py
python3 probes/api_10_coverages.py
python3 probes/api_11_getcapabilities.py
python3 probes/api_13_data_requests.py
python3 probes/api_14_arcgis_cnig.py
python3 probes/api_15_varios.py
python3 probes/api_16_series_limit.py
python3 probes/api_17_build_inventory.py
python3 probes/api_18_build_md.py
```
