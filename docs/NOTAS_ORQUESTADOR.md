# Pruebas iniciales del orquestador — 2026-12-17

Primera mano a los servicios, antes de los informes de los subagentes. Todo con
`User-Agent: ign-cli-research/0.1 (probe)` desde el servidor (Oracle Cloud).

| Prueba | URL | HTTP | Tamaño | Tiempo | Resultado |
| --- | --- | --- | --- | --- | --- |
| Landing Features | https://api-features.ign.es/ | 200 | 3.140 B | 0,05 s | JSON, OGC API Features |
| Colecciones | https://api-features.ign.es/collections?f=json | 200 | 75.871 B | 0,06 s | 11 colecciones |
| Landing Processes | https://api-processes.idee.es/ | 200 | 2.274 B | 0,09 s | JSON |
| Procesos | https://api-processes.idee.es/processes | 200 | 29.745 B | 0,78 s | 11 procesos |
| Landing Maps | https://api-maps.ign.es/ | 200 | 3.034 B | 0,08 s | JSON |
| Centro de descargas | https://centrodedescargas.cnig.es/CentroDescargas/ | 200 | 4.984 B | 0,06 s | HTML (accesible hoy desde aquí) |
| Elevación Almería | POST /processes/getElevation/execution (WKT) | 200 | 80 B | 0,08 s | `{"id":"GetElevacion","values":[17.261]}` |
| Elevación con GeoJSON | mismo, geom GeoJSON | 200 | 80 B | — | `InvalidParameterValue` / «Error updating job» (limitación del servicio) |
| Buscar por nombre | `/collections/namedplace/items?etiqueta=Sierra Nevada&limit=3&f=json` | 200 | — | — | 3 resultados (Sierra Nevada, Montaña / Paraje / Paraje) |
| `q=` libre en namedplace | `?q=Sierra Nevada` | 200 | — | — | **No filtra**: devuelve el primero de la colección (Cabo Ortegal) |
| Transformar 4326→25830 | POST /processes/coordinatesTransform/execution | 200 | 80 B | 0,06 s | `InvalidParameterValue` / «Error updating job» (falta ajustar la entrada; lo investiga el subagente de pruebas) |
| Perfil de elevación | POST /processes/elevationProfile/execution | 200 | 80 B | 1,4 s | igual: error de job con WKT; la entrada es MultiPoint/GeometryCollection, no LineString |
| Mapa WMS Madrid | `wms-inspire/ign-base` GetMap, IGNBaseTodo, BBOX 40.40,-3.72,40.43,-3.68, 400×400 | 200 | 170.194 B | 2,7 s | PNG válido |

## Lecturas

- **API-Features**: catálogo = administrativo (administrativeboundary, administrativeunit),
  topónimos (namedplace, nuc, opob, sin_toponimo) y redes geodésicas (red_ergnss, red_nap,
  red_regente, red_roi, red_mareografos). No admite CQL2 (no aparece en funcionamiento), sí
  consulta por propiedad (queryables) y `q` libre no sirve aquí.
- **API-Processes**: getElevation y similares responden de forma síncrona (no hay id de job que
  sondear). `getElevation` funciona con WKT; con GeoJSON falla. Los errores del servidor llegan
  con HTTP 200 — hay que mirar el cuerpo, no solo el código.
- **API-Maps**: hay que mirar su OpenAPI; no hay colecciones.
- **WMS**: el GetMap funciona y es rápido (~2,7 s para 400×400); debe ser la vía de "render" del MVP.
- **Fecha**: 2026-12-17.

Probe de estas pruebas: `probes/00_orquestador_pruebas_iniciales.sh`.
