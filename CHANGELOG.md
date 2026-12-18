# Changelog

Todos los cambios relevantes de `ign-cli` se documentan en este fichero.

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [SemVer 2.0.0](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-18

### Corregido
- `bounds` (`_validate_polygon_rings`): exige anillos cerrados (primera y última posición idénticas) en todos los anillos exteriores, huecos interiores y polígonos de `MultiPolygon`, rechazando anillos abiertos con `SCHEMA_CHANGED` (código `7`) sin autocerrar ni escribir/sobrescribir `--out`.
- `ortho` (`_is_blank_png`): corrige un falso `NO_DATA` (`3`) en PNG RGBA con filas mixtas (primera fila totalmente transparente con RGB variable y filas posteriores opacas uniformes) separando de forma independiente uniformidad y transparencia desde la fila 0.

### Cambiado
- Extraída la validación estructural de imágenes (PNG/JPEG/TIFF) y la detección de teselas vacías de `http.py` al módulo dedicado `src/ign_cli/images.py`, manteniendo re-exportaciones compatibles en `ign_cli.http`.
- Actualizado `README.md` con comandos copiables de instalación pública (`uv tool install`, `pipx install`, `pip install` fijados a `@v0.1.1`) y documentación precisa de las limitaciones de la detección de teselas vacías.

## [0.1.0] - 2026-12-17

### Añadido
- Núcleo CLI (`click` + `httpx` + stdlib): envoltorio JSON estable `{command, ok, results, meta}`, errores JSON en `stderr`, códigos de salida estables (`0, 1, 2, 3, 4, 5, 6, 7, 130`), opciones globales antes y después de subcomandos, caché XDG atómica con TTL y preservación de `retrieved_at` original, y `--dry-run`.
- Validación semántica y estructural: detección de errores lógicos en HTTP 200 (`InvalidParameterValue`, `<ServiceExceptionReport>`), validación estructural en stdlib de PNG/JPEG/TIFF (rechazando ficheros truncados antes de escribir en disco), verificación de dimensiones reales en `map`/`ortho`/`dem`, validación estricta de `distancias_sub` y huecos sin cobertura en `profile`, validación de entidades y geometrías en `search`/`bounds`, y control de redirecciones HTTPS y paginación.
- Invalidación automática de caché ante respuestas con esquema incompatible (`SchemaChangedError`) o entradas corruptas, y diagnósticos `--verbose` sin romper el JSON de `stderr`.
- Atribución CC BY 4.0 obligatoria por producto (`attribution.py`, `LICENSE` MIT, `NOTICE`), incluyendo `"attribution"` en cada línea de `--format ndjson`.
- 9 comandos MVP:
  - `elevation`: altitud de punto(s), ficheros GeoJSON `--points` y `--bbox --stats`.
  - `profile`: perfil de elevación entre dos puntos (`MULTIPOINT` WKT, deduplicación de extremos).
  - `bounds`: límites administrativos (`skipGeometry=true` por defecto, `--geometry`, `--out` GeoJSON).
  - `map`: mapas base y ortofotos vía WMS 1.3.0 (`1..4096 px`, inversión automática `lat,lon`).
  - `ortho`: ortofotos actuales e históricas (`--year`, `--list-years`, detección de teselas vacías por contenido decodificado JPEG/PNG).
  - `transform`: transformación de coordenadas entre CRS (`coordinatesTransform`).
  - `search`: búsqueda de topónimos NGBE (`namedplace` vía `etiqueta=`/`bbox=`).
  - `dem`: recorte MDT/MDS vía WCS 2.0.1 (`EPSG:25830` directo o transformación 4-esquinas desde `EPSG:4326`, lectura real de dimensiones TIFF/PNG).
  - `quakes`: terremotos recientes de últimos 10 días vía GeoRSS con filtros en cliente.
- Suite de pruebas offline con fixtures reales recortados y tests de integración `live` opt-in (`IGN_CLI_LIVE=1`).
- Workflow CI de GitHub Actions (`ruff`, `mypy`, `pytest` sin red y `build`).

### Pospuesto fuera de v0.1
- Servidor MCP (`ign mcp`), geocodificación de CartoCiudad, localización/descarga LiDAR y Centro de Descargas CNIG (reCAPTCHA), `landcover` y extras pesados (`pyproj`, `shapely`, `rasterio`).
