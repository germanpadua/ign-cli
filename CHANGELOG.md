# Changelog

Todos los cambios relevantes de `ign-cli` se documentan en este fichero.

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [SemVer 2.0.0](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-26

### Añadido
- Gestión de proveedores WMS con `providers list/info/check/refresh`, detección de cambios y conservación de la última copia válida.
- Catastro estatal en `parcel` y `buildings`, exportación GeoJSON y consultas de solo lectura por MCP.
- `atlas --all-years` consulta las alternativas por año, evita duplicar píxeles idénticos e identifica recortes similares. El visor incluye sugerencias, ajuste a pantalla y motivos de descarte.
- Visor HTML del atlas rediseñado (100 % offline, CSP estricta): temas oscuro/claro, comparación lado a lado sincronizada con retícula y coordenadas WGS84 al pasar el cursor, botón para intercambiar A↔B, zoom con rueda centrado en el cursor y pellizco táctil, doble clic, atajos de teclado (`?`), reproductor timelapse, línea temporal interactiva, filtros por proveedor y banda, escala métrica dinámica, pantalla completa y exportación PNG de la comparativa actual vía `<canvas>`.
- [Plan de producto](docs/PLAN.md), buscador `timeline` por zona y fecha, `ortho --place` y consulta de cronología por MCP.
- `atlas` genera HTML autónomo con comparador, zoom, opacidad y exportación de imágenes. Las consultas informan de capas omitidas y fallos de proveedores.
- Ortofotos de las 17 comunidades autónomas y del Ayuntamiento de Madrid, consulta de cobertura, comparación con el extra `images` y World Files para map y ortho.
- CartoCiudad directo e inverso, `landcover` sobre SIOSE AR 2017 con las 47 etiquetas CODIIGE, consulta puntual (`--lat/--lon`), exportación GeoJSON (`--out`) y `skipGeometry=true` por defecto, perfiles GPX y GeoJSON, mallas OBJ y STL.
- Esquemas de entrada con `describe` y servidor de consultas MCP por stdio con el extra `mcp`.

### Corregido
- Los identificadores WMS con espacios se codifican con `%20` para evitar errores de capa inexistente en IDEM.
- Herencia WMS 1.3.0 de extensiones de grupo (`extent_source="inherited"`) y promoción de capas anidadas con `<Name>` repetido, corrigiendo `andalucia-1956`, `catalunya` y `andalucia-2020` sin ocultar cajas explícitas inválidas.
- Los sondeos de cobertura usan PNG por defecto y devuelven cobertura desconocida cuando no pueden determinar la uniformidad de la imagen.
- Errores estructurados ante desbordamientos numéricos y filtros incompatibles de ortho.
- Comprobación de dimensiones WCS y de claves, escala y extensión GeoTIFF cuando están presentes, admitiendo recortes remuestreados por WCS en bboxes no alineados y transformados desde `EPSG:4326`.
- Omisión de argumentos opcionales `None` en invocaciones MCP y validación de precondiciones locales (`--out`, `--world-file` y extra `images`) antes de consultar CartoCiudad en `ortho --place`.
- Trazabilidad de las operaciones por lotes, páginas y esquinas transformadas.

### Cambiado
- Actualizada la versión del paquete a `0.2.0`, `CONTRACTS_VERIFIED_AT` a `2026-12-26` y las referencias de instalación, extras e imágenes de `README.md` a URLs absolutas para PyPI.

## [0.1.4] - 2026-12-18

### Corregido
- **Decodificador JPEG baseline unificado (`images.py`):** consolidadas `validate_jpeg_structure` y `_is_blank_jpeg` sobre una única implementación (`_inspect_jpeg` + `_decode_jpeg_baseline_scan`), eliminando la lógica duplicada de decodificación.
- **Tablas de cuantización DQT obligatorias (`images.py`):** `SOF`/`SOS` validan la presencia y definición de todas las tablas `DQT` (`0xDB`) referenciadas por cada componente del escaneo.
- **Cobertura exacta de componentes en JPEG baseline (`images.py`):** rechazados JPEG multiescaneo a los que les falte algún componente declarado en `SOF0` o contengan componentes duplicados.
- **Detección de teselas vacías multiescaneo (`images.py`):** `_is_blank_jpeg` evalúa la uniformidad DC/AC a través de todos los escaneos `SOF0`, evitando falsos positivos y falsos negativos cromáticos.
- **Marcadores `RST` fuera de escaneo (`images.py`):** rechazados marcadores `RST0..RST7` situados antes de `SOS` o fuera del flujo entropía.
- **JPEG baseline con múltiples escaneos, Huffman, `SOF0` y `RST` (`images.py`):** validados todos los escaneos `SOS` en `SOF0` (incluidos escaneos no entrelazados de 1 componente), validación estricta de longitudes/códigos Huffman (incluido rechazo de códigos reservados todo-unos), precisión estricta de 8 bits y componentes únicos en `SOF0`, y comprobación de secuencia/conteo de `RST0..RST7`.
- **Pruebas de regresión (`tests/test_regressions_v013.py`, `tests/test_regressions_v014.py`):** ejecutada la prueba de bucle PNG en subproceso con `timeout=5`, añadida comprobación de recuperación tras invalidación de caché para coordenadas gigantes y añadidas pruebas para DQT, componentes faltantes/duplicados, teselas vacías multiescaneo, Huffman inválido y `RST`.

## [0.1.3] - 2026-12-18

### Corregido
- **Descompresión PNG acotada (`images.py`):** corregido un posible bucle infinito en `_validate_png_idat_stream` y `_is_blank_png` cuando un PNG incluye datos adicionales tras el fin del flujo `zlib` (`decompressor.eof` + `unconsumed_tail`/`unused_data`), rechazando la imagen con `SCHEMA_CHANGED` (`7`) sin bloquearse.
- **Validación completa de JPEG baseline (`images.py`, `http.py`, `maps.py`, `wcs.py`):** `validate_jpeg_structure` ahora valida **todos** los bloques MCU en JPEG baseline `SOF0` mediante tablas Huffman rápidas (LUT de 8 bits + respaldo de 9–16 bits) y segmentos de reinicio `RSTn`, rechazando JPEG truncados a mitad de escaneo aunque conserven `EOI`; además `get_image_with_dimensions` evita validar dos veces la misma imagen.
- **Publicación atómica exclusiva estricta (`output.py`):** eliminado el fallback no atómico `_write_exclusive_fallback`; si el sistema de ficheros no soporta enlaces duros para publicación exclusiva sin `--force`, devuelve un `UsageError` controlado sin publicar ningún fichero parcial.
- **Diagnósticos `--verbose` en errores de validación (`http.py`):** `_record_diag(resp)` se ejecuta antes del validador semántico para que respuestas HTTP 200 rechazadas con `SCHEMA_CHANGED` o `UPSTREAM_ERROR` incluyan también sus diagnósticos HTTP en `stderr`.
- **Coordenadas GeoJSON extraordinariamente grandes (`features.py`):** `_parse_lon_lat` y `_parse_position` capturan `OverflowError` como `SchemaChangedError` (`7`) y conservan la precisión exacta de enteros grandes al comparar los extremos de anillos 3D.

### Cambiado
- **Presentación en `README.md`:** actualizado el titular introductorio, añadida la tabla de preguntas reales por comando, documentado el alcance de la validación completa de MCUs en JPEG baseline y actualizada la versión a `0.1.3`.

## [0.1.2] - 2026-12-18

### Corregido
- **Integridad de imágenes (`images.py`, `http.py`, `maps.py`):**
  - `validate_png_structure` ahora valida IHDR completo (`color_type`/`bit_depth`, compresión, filtro, entrelazado), `PLTE` obligatorio en PNG indexados, contigüidad de `IDAT` y descompresión zlib completa en streaming con verificación de bytes de filtro y tamaño esperado (con límite de memoria anti-zip-bomb), convirtiendo errores de decodificación en `SCHEMA_CHANGED` (`7`) antes de escribir en disco o sobrescribir `--force`.
  - `_is_blank_png` convierte `zlib.error` en `SchemaChangedError` (`7`) y detecta correctamente PNG indexados (`color_type=3`) completamente transparentes mediante `tRNS`.
  - `validate_jpeg_structure` valida tablas `DHT`, parámetros `SOS`, flujo entropía no vacío hasta `EOI` (incluidos múltiples escaneos progresivos) y coeficientes DC/AC de MCUs en `SOF0`, rechazando JPEGs corruptos o vacíos con `SCHEMA_CHANGED` (`7`).
- **Escritura atómica exclusiva (`output.py`):** `write_atomic_bytes(..., force=False)` usa publicación atómica exclusiva (`os.link` con fallback `O_CREAT | O_EXCL`) para evitar carreras TOCTOU que pudieran sobrescribir ficheros creados concurrentemente sin `--force`.
- **Aislamiento de `--no-cache` (`cache.py`, `http.py`):** cuando la caché está desactivada (`--no-cache` / `IGN_CLI_NO_CACHE=1`), `DiskCache.delete` y `HttpClient` no leen, escriben ni eliminan entradas previas en disco.
- **Paginación, caché de bucles y anillos 3D (`features.py`):**
  - `bounds` ajusta el límite de páginas dinámicamente según `--max-features` y el tamaño de página (permitiendo recuperar hasta 200 entidades con `--geometry` / `--out` sin fallar a las 100).
  - La detección de bucles en enlaces `next` se ejecuta dentro del bloque que invalida la caché ante `SchemaChangedError`, evitando envenenar la caché durante 30 días.
  - `_validate_polygon_rings` compara la posición completa de los extremos incluyendo la coordenada `Z` y la dimensionalidad en anillos GeoJSON 3D.
- **Diagnósticos `--verbose` y `--quiet` (`output.py`, `http.py`, `cli.py`):** `--verbose` emite diagnósticos HTTP en JSON por `stderr` (`{"diagnostics": [...]}` en éxito o dentro de `{"error": ..., "diagnostics": [...]}` en fallo) sin romper el contrato JSON ni `stdout`; `--quiet` suprime estos diagnósticos.

### Cambiado
- **Empaquetado y CI (`MANIFEST.in`, `pyproject.toml`, `.github/workflows/ci.yml`):** añadido `MANIFEST.in` para incluir `tests/` y `tests/fixtures/` completos en el `sdist`, actualizado `requires = ["setuptools>=77.0.3"]` con `license-files = ["LICENSE", "NOTICE"]`, y añadida verificación en CI del `wheel` (sin dependencias de desarrollo ni extras pesados) y de los tests ejecutados desde el `sdist` extraído.
- **Documentación (`README.md`, `docs/USAGE.md`, `SECURITY.md`):** eliminados enlaces rotos a `CLI_SPEC.md`/`PLAN.md`, actualizadas imágenes de `README.md` a URLs absolutas para PyPI, actualizado `SECURITY.md` para el repositorio público y actualizada la versión a `0.1.2`.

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
