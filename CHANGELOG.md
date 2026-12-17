# Changelog

Todos los cambios relevantes de `ign-cli` se documentan en este fichero.

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [SemVer 2.0.0](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-17

### Añadido
- Núcleo CLI (`click` + `httpx` + stdlib): envoltorio JSON estable `{command, ok, results, meta}`, errores JSON en `stderr`, códigos de salida estables (`0, 1, 2, 3, 4, 5, 6, 7, 130`), opciones globales antes y después de subcomandos, caché XDG atómica con TTL y `--dry-run`.
- Validación semántica HTTP: detección de errores lógicos en HTTP 200 (`InvalidParameterValue`, `<ServiceExceptionReport>`), validación de `Content-Type` y magic bytes (`PNG`/`JPEG`/`TIFF`), límite de lectura en streaming, reintentos ante `RemoteProtocolError`/`429`/`5xx`/timeout e invalidación automática de caché corrupta.
- Atribución CC BY 4.0 obligatoria por producto (`attribution.py`, `LICENSE` MIT, `NOTICE`).
- 9 comandos MVP:
  - `elevation`: altitud de punto(s), ficheros GeoJSON `--points` y `--bbox --stats`.
  - `profile`: perfil de elevación entre dos puntos (`MULTIPOINT` WKT, deduplicación de extremos).
  - `bounds`: límites administrativos (`skipGeometry=true` por defecto, `--geometry`, `--out` GeoJSON).
  - `map`: mapas base y ortofotos vía WMS 1.3.0 (`1..4096 px`, inversión automática `lat,lon`).
  - `ortho`: ortofotos actuales e históricas (`--year`, `--list-years`, detección relativa de teselas vacías).
  - `transform`: transformación de coordenadas entre CRS (`coordinatesTransform`).
  - `search`: búsqueda de topónimos NGBE (`namedplace` vía `etiqueta=`/`bbox=`).
  - `dem`: recorte MDT/MDS vía WCS 2.0.1 (`EPSG:25830` directo o transformación 4-esquinas desde `EPSG:4326`, lectura real de dimensiones TIFF/PNG).
  - `quakes`: terremotos recientes de últimos 10 días vía GeoRSS con filtros en cliente.
- Suite de pruebas offline con fixtures reales recortados y tests de integración `live` opt-in (`IGN_CLI_LIVE=1`).
- Workflow CI de GitHub Actions (`ruff`, `mypy`, `pytest` sin red y `build`).

### Pospuesto fuera de v0.1
- Servidor MCP (`ign mcp`), geocodificación de CartoCiudad, localización/descarga LiDAR y Centro de Descargas CNIG (reCAPTCHA), `landcover` y extras pesados (`pyproj`, `shapely`, `rasterio`).
