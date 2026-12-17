# Contexto compartido de la investigación ign-cli

Fecha de trabajo: 2026-12-17. Directorio: `/home/ubuntu/workspace/proyectos/ign-cli/`.

## Qué se investiga

Viabilidad de `ign-cli`: CLI open source (y MCP opcional) para que agentes de IA accedan a los
servicios y datos del IGN (Instituto Geográfico Nacional) y del CNIG (Centro Nacional de
Información Geográfica), como contribución a Reforma Digital (https://reforma-digital.es,
https://github.com/samuelcorsan/reforma-digital). El dueño es Data Scientist, sus proyectos:
tiny-madrid, slop-madrid, isometric-spain (mapas 3D isométricos de España con datos LiDAR PNOA).

## Hechos ya comprobados (no repetir, se puede ampliar)

- Reforma Digital es un monorepo pnpm en TypeScript (apps/, packages/, sites/, clis/). Las CLIs
  viven en `clis/<nombre>/upstream` como submódulos de terceros + un README por CLI. Hay 5-6:
  alsa, digimobil, renfe, vinted, vodafone, wallapop. No hay nada de IGN/CNIG todavía.
  Requisitos en `clis/README.md`: licencia compatible MIT, JSON en cada orden, código de salida
  estable, cuenta si la necesita, acciones que cambian algo, orden `mcp` preferida, acordar antes
  con el autor y los mantenedores; si hay MCP propio, va en `packages/` con README.
- El clon de reforma-digital está en `/tmp/reforma-digital` (depth 1).
- En el servidor (Oracle Cloud, IP de datacenter) el CNIG (`centrodedescargas.cnig.es`) ha dado
  problemas de bloqueo por IP en trabajos anteriores; si algún servicio responde 403/429 desde
  aquí, anotarlo como limitación del entorno y buscar espejos/alternativas sin eludir controles.

## Reglas de la investigación

- Empírico: cada afirmación con URL, fecha (2026-12-15), código HTTP y tamaño. No inventar
  endpoints, parámetros ni resultados.
- Clasificar cada funcionalidad: VERIFIED / PARTIAL / DOCUMENTED / BLOCKED / UNAVAILABLE.
- Sin descargas masivas, sin eludir autenticación ni restricciones. Cortesía: esperar entre
  peticiones, timeout 20-30 s, User-Agent claro (`ign-cli-research/0.1 (probe)`).
- Guardar scripts reproducibles en `probes/` y muestras pequeñas (<50 KB) en `samples/`.
- No hacer commits, publicaciones ni pull requests. No implementar la CLI completa.

## Hallazgo temprano del orquestador (2026-12-17)

- `api-processes.idee.es` responde **de forma síncrona** (HTTP 200 con el resultado en el cuerpo, no
  hay que sondear un job). `getElevation` funciona con WKT: `{"inputs":{"geom":"POINT(-2.46 36.84)",
  "formato":"wkt"}}` → `{"id":"GetElevacion","values":[17.261]}` (Almería, 17,26 m).
- Con `geom` en GeoJSON el servicio devuelve HTTP 200 y el error `{"code":"InvalidParameterValue",
  "description":"Error updating job"}`: es una limitación del servicio, no del cliente.
- Colecciones de `api-features.ign.es`: administrativeboundary, administrativeunit, namedplace, nuc,
  opob, sin_toponimo, red_ergnss, red_nap, red_regente, red_roi, red_mareografos.
- Procesos de `api-processes.idee.es`: simplifiedStatistics, getElevation, bufferElevation,
  elevationProfile, coordinatesTransform, unitConversion, coordinatesTransformGML, bsq-fotogramas,
  radiacion_solar, entidad_cercana, echo.
