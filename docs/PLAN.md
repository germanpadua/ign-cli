# Plan de producto de ign-cli

Plan activo desde el 25/12/2026. Las versiones son hitos propuestos, sin fechas de publicación. El [archivo de investigación](research/ROADMAP.md) conserva el planteamiento original. Las casillas indican trabajo verificado en el checkout. Las publicaciones se deciden por separado.

## Primera entrega local

La [guía del buscador y el atlas](USAGE.md#buscar-vuelos-y-crear-un-atlas) reproduce la consulta de Alcalá de Henares. El 25/12/2026 se obtuvieron 64 candidatas, se probaron cuatro imágenes y se conservaron tres (1946, 1999 y 2025). La muestra PNOA de 2012 era uniforme. Se comprobó el HTML en Chrome sin red, incluidos arrastre, zoom, opacidad y vista móvil. Estas cifras describen una ejecución concreta.

El 26/12/2026 se amplió la prueba a 3 km de radio y se revisaron las 70 candidatas con `--all-years`. El visor conservó 49 imágenes de 32 años iniciales (1946–2025). Se excluyeron 20 recortes uniformes y uno prácticamente blanco. Hay ocho coincidencias visuales entre fuentes y ningún duplicado exacto entre las imágenes conservadas. El recorte de 2012 contiene imagen solo en parte de la zona ampliada. Verificación offline en Chrome con y sin filtro anual, exportación PNG, arrastre, zoom y vista móvil.

El 26/12/2026 se integraron la gestión de proveedores y el Catastro estatal. Se comprobaron los 22 proveedores con respuestas WMS archivadas y se probó la actualización de Madrid en un directorio temporal. El WFS de parcelas devolvió la misma referencia por punto y por identificador. Se exportaron 74 huellas en el recorte de Puerta del Sol de la guía.

El siguiente bloque es la selección de capas por antigüedad y resolución con comprobación de cobertura. Quedan pendientes los adaptadores forales y el histórico cartográfico anterior a los vuelos.

## 0.2 · Consolidar el CLI

- [x] CartoCiudad directo e inverso, rutas GPX/GeoJSON, SIOSE AR (CODIIGE), mallas OBJ/STL, World Files, comparativas, introspección y MCP de lectura.
- [x] Incorporar fuentes de las 17 comunidades. Distinguir cobertura declarada de una imagen comprobada. Mantener restricciones y atribución por fuente.
- [ ] Consolidar pruebas de instalación del núcleo y extras en CI. Documentar la compatibilidad de opciones, revisar cambios públicos y preparar notas de versión.
- [ ] Publicar solo tras la decisión de versión y autorización de etiqueta, push y PyPI.

## 0.3 · Encontrar y elegir imágenes por lugar

- [x] Resolver nombre, dirección, coordenadas o rectángulo. Seleccionar PNOA y catálogos pertinentes. Ordenar por intervalo, expresar fechas desconocidas y permitir filtrar proveedores y años.
- [x] Permitir consultas de cobertura acotadas, informar de fuentes caídas y ofrecer un plan sin red con `--dry-run`.
- [x] Separar el registro de fuentes de la lógica Python e incorporar `providers list/info/check/refresh`. Guardar origen, fecha, condiciones declaradas, bandas, resolución y extensión en una copia atómica por proveedor.
- [ ] Completar licencias por vuelo donde WMS solo declara condiciones generales. Detectar nuevos vuelos publicados en endpoints separados.
- [x] Incorporar `--place` y `--radius` a `ortho`, publicar `timeline` por MCP y extraer pistas de bandas y resolución del catálogo.
- [ ] Incorporar `--oldest`, `--latest` y `--best-resolution` a descargas. Detectar republicaciones por identificador de vuelo. Mantener alternativas cuando el origen sea incierto.
- [ ] Compartir el selector de ubicación con mapas, relieve, límites, consultas por municipio y MCP. Ofrecer desambiguación explícita de homónimos.

Criterio de cierre. Desde una dirección se obtiene una selección reproducible y atribuida, con la explicación de las capas descartadas. Probar fronteras, islas, fallos parciales y registros sin fecha.

## 0.4 · Parcelas y edificios

- [x] Verificar los contratos públicos INSPIRE de parcelas y edificios del Catastro estatal, GML, ejes y límites de consulta.
- [ ] Verificar por separado los contratos de Navarra, Álava, Bizkaia y Gipuzkoa antes de incorporar proveedores forales.
- [x] Implementar `parcel` por referencia o punto y `buildings` por zona o radio. Exportar GeoJSON con identificadores, huella, superficie y plantas cuando consten. Excluir titularidad y datos protegidos.
- [x] Verificar parcelas con huecos, varias construcciones, referencias inexistentes y límites territoriales. No deducir precisión jurídica de una intersección.

## 0.5 · Historia cartográfica y atlas

- [x] Construir un HTML autónomo con cronología, comparación deslizante, zoom sincronizado, transparencia, fuentes y exportación. Previsualizar el coste antes de consultar imágenes.
- [ ] Incorporar a `historic` minutas, primeras ediciones MTN50, series MTN25, planos urbanos, cartografía militar y mapas digitalizados. Verificar por colección acceso, licencia, georreferenciación, fecha de vuelo y edición.
- [x] Añadir `--all-years` con escritura por bloques, revisión de alternativas por año, detección de píxeles idénticos y avisos de similitud entre proveedores.
- [ ] Incorporar límites administrativos, mapas históricos, progreso y presupuesto en bytes. Ofrecer timelapse mediante el extra de vídeo.

Criterio de cierre. Dos épocas comparables en un navegador sin red, sin presentar una imagen sin fecha como contemporánea ni enviar consultas a terceros al abrir el archivo.

## 0.6 · Mosaicos y descargas

- [ ] Dividir en teselas alineadas en una cuadrícula común, estimar peticiones, píxeles, bytes y coste en disco. Respetar límites de tamaño y restricciones de descarga por servicio.
- [ ] Implementar manifiesto reanudable, caché binaria opcional, modo offline y concurrencia limitada por proveedor. Comprobar una interrupción a mitad de mosaico y equivalencia con un recorte pequeño.
- [ ] Verificar bordes, píxeles sin datos, CRS y transformación afín. Ampliar la validación GeoTIFF y la detección de imágenes progresivas.

## 0.7 · Análisis e informes

- [ ] Conectar hidrografía, carreteras y ferrocarriles. Investigar INE y satélite con sus fechas, escalas y permisos.
- [ ] Implementar distancia, área y entidad más cercana. Añadir pendiente, sombreado, curvas de nivel, visibilidad y cuencas con el extra geoespacial. Probar superficies sintéticas y unidades.
- [ ] Comparar cambios con imágenes alineadas, máscaras y advertencias sobre sombras, estaciones y resolución.
- [ ] Ofrecer `inspect` en JSON y `report` en HTML con fechas, incertidumbre, atribución por dato y resultados parciales. Validar que una fuente caída no oculta otras.

## 0.8 · Escenas urbanas

- [ ] Construir `scene` con terreno y ortofoto (LOD0), edificios extruidos (LOD1) y cubiertas solo cuando haya evidencia suficiente (LOD2). Diferenciar observaciones y estimaciones en cada entidad.
- [ ] Añadir MDS, viales, agua y usos del suelo. Exportar GLB/glTF, CityJSON, 3D Tiles y proyectos de Blender y QGIS. Conservar OBJ/STL y documentar origen, ejes, escala y datum.
- [ ] Comprobar una escena pequeña con coordenadas de control y edificios sin altura disponible.

## 0.9 y 1.0 · Operación y contratos estables

- [ ] Añadir `doctor`, `cache stats/clean`, autocompletado y `explain`. Probar la limpieza en una caché temporal sin borrar datos ajenos.
- [ ] Mantener fixtures redistribuibles, pruebas de contrato por proveedor, comprobaciones periódicas optativas y benchmarks de memoria y tiempo. Ensayar caídas, respuestas vacías y esquemas cambiados.
- [ ] Probar por separado núcleo, `images`, `mcp`, futuros `geo`, `3d`, `video` y `all`. Fijar esquemas, códigos de salida, compatibilidad de CLI y MCP, ejemplos ejecutables y guía de migración antes de 1.0.

## Criterios comunes

Mantener Python 3.11+, Click, HTTPX y biblioteca estándar en el núcleo. Conservar JSON, NDJSON, errores estructurados, atribución, escrituras atómicas y pruebas sin red. Evitar la automatización de descargas protegidas. Para cada entrega actualizar la guía, el registro de cambios y este plan con resultados reproducibles y límites observados.
