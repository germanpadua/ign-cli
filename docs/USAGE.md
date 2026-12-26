# Guía de uso de `ign-cli`

CLI *agent-first* en Python `>=3.11` (licencia MIT) para consultar servicios geoespaciales oficiales de España (IGN, CNIG, IDEE) sin cuentas, sin claves y sin LLMs internos.

> **Aviso:** proyecto comunitario no oficial, no afiliado ni avalado por el IGN, CNIG ni SCNE.  
> **Archivo histórico:** la documentación técnica de investigación previa está archivada en [`docs/research/`](research/REPORT.md).

---

## Instalación local

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/ign --version
```

Dependencias del núcleo: únicamente `click>=8.1`, `httpx>=0.27` y biblioteca estándar.

---

## Contrato de salida y opciones globales

- **`stdout`:** un único objeto JSON `{command, ok, results, meta}` con `meta.attribution` obligatorio según el proveedor.
- **`--format ndjson`:** emite una línea JSON por elemento de `results`, incluyendo `"attribution"` en cada línea.
- **`stderr`:** errores siempre en JSON `{"error":{"code","message",...}}`. Con `--verbose` (salvo `--quiet`), las respuestas exitosas emiten `{"diagnostics":[...]}` en `stderr` y los errores añaden `"diagnostics":[...]` en el mismo objeto JSON.
- **Opciones globales** (válidas **antes o después** de cualquier subcomando; en `transform` siempre antes de `--`):
  `--format json|pretty|ndjson`, `--timeout SEG`, `--retries N`, `--no-cache`, `--cache-dir DIR`, `--crs EPSG:4326|EPSG:25830|CRS84`, `--provenance`, `--dry-run`, `-q/--quiet`, `-v/--verbose`, `--help` (`--version` solo en la raíz `ign --version`).

### Códigos de salida

| Código | Significado |
|---|---|
| `0` | Éxito (`ok: true`) |
| `1` | Error interno inesperado |
| `2` | Uso incorrecto (argumentos, CRS, `--bbox`, `--out` existente o error de escritura local) |
| `3` | Sin datos / fuera de cobertura (`NO_DATA`) |
| `4` | Error de red o timeout (`NETWORK` / `TIMEOUT`) |
| `5` | Error del servicio upstream (HTTP 5xx o error XML/JSON en HTTP 200) |
| `6` | Bloqueado o limitado (`403` / `429`) |
| `7` | Cambio de esquema o `Content-Type` inesperado (`SCHEMA_CHANGED`) |
| `130` | Interrumpido por usuario (`Ctrl-C`) |

---

## Comandos del MVP

| Comando | Descripción | Ejemplo |
|---|---|---|
| `elevation` | Altitud de punto(s), GeoJSON `--points` o `--bbox --stats` | `ign elevation --lat 36.84 --lon -2.46` |
| `profile` | Perfil de elevación entre dos puntos (`LAT,LON`) | `ign profile --from 37.0945,-3.3960 --to 37.0558,-3.3661 --distance 100` |
| `bounds` | Límites administrativos (`skipGeometry=true` por defecto; `--out` implica `--geometry`; solo CRS geográfico) | `ign bounds --name "Almería" --level municipio` |
| `map` | Mapa base (`ign-base`) u ortofoto (`pnoa`) vía WMS 1.3.0 (`1..4096 px`) | `ign map --bbox -2.50,36.80,-2.42,36.88 --size 512x512 --out mapa.png` |
| `ortho` | Ortofoto PNOA actual, histórica (`--year YYYY`) o listado (`--list-years`) | `ign ortho --bbox -3.72,40.40,-3.68,40.43 --year 2020 --out madrid-2020.jpg` |
| `transform` | Transformación de coordenadas (usar `--` antes de valores negativos; flags globales antes de `--`) | `ign transform --from 4326 --to 25830 -- -2.46 36.84` |
| `search` | Topónimos NGBE (`etiqueta=` coincidencia exacta o `--bbox`) | `ign search "Sierra Nevada" --limit 5` |
| `dem` | Recorte MDT/MDS en GeoTIFF/PNG vía WCS 2.0.1 (auto-transforma 4 esquinas si entra en 4326) | `ign dem --bbox 439800,4474600,440000,4474800 --crs EPSG:25830 --res 25 --out mdt.tif` |
| `quakes` | Terremotos recientes en España (últimos 10 días, GeoRSS IGN) | `ign quakes --min-mag 3.0 --limit 5` |

---

## Licencias y atribución

- El código fuente es **MIT** ([`LICENSE`](../LICENSE)).
- Los datos del IGN / CNIG / SCNE se rigen por **CC BY 4.0** ([`NOTICE`](../NOTICE), Orden FOM/2807/2015).
- Catastro y servicios regionales publican sus propias condiciones. Conserva la atribución específica de cada fuente.
- No se automatizan descargas del Centro de Descargas del CNIG protegidas por reCAPTCHA.

## Ampliaciones del checkout local

Instala con `python -m pip install -e ".[images,mcp]"`. Los extras añaden Pillow para el montaje comparativo y el SDK de MCP para stdio. El resto de los comandos funcionan con el núcleo.

### Gestión de proveedores

```bash
ign providers list
ign providers info galicia
ign providers check madrid
ign providers refresh madrid --dry-run
ign providers refresh madrid --provenance
ign providers info madrid
```

- `list` muestra el registro incluido en el paquete. `info` lee la ficha y, si existe, la última copia local. Antes de la primera actualización, las fuentes dinámicas no tienen capas guardadas. Ambas operaciones funcionan sin red.
- `check` pide GetCapabilities directamente al proveedor y comprueba la versión WMS, GetMap, formatos y capas. En series locales verifica cada servicio configurado. No descarga ortofotos ni cambia la copia. `changes` compara con la última copia y vale `null` si no existe.
- `refresh` realiza las mismas comprobaciones y publica un único JSON por proveedor en `<cache-dir>/providers/`. Si una petición falla, un vuelo esperado desaparece o toda la cobertura es inválida, se conserva la copia anterior. Un catálogo dinámico puede ganar o perder capas. La actualización no incorpora nuevos servidores ni modifica las URL del paquete. Para series locales comprueba los años ya registrados.
- `ortho --list-years`, `ortho --coverage`, `timeline` y `atlas` reutilizan la copia durante 24 horas. Después, `info` aún la ofrece con `snapshot_current=false`. `--no-cache` omite las copias y excluye `refresh`. Usa `--cache-dir` para aislar las pruebas.
- `extent_source` identifica la caja geográfica utilizada. Una extensión inválida puede sustituirse por otra válida de la misma capa en EPSG:4326 o CRS:84. Las capas WMS sin caja propia heredan la de su grupo (`extent_source="inherited"`). `unknown_extents` enumera las que no se han podido verificar. El servicio puede no declarar condiciones, atribución, resolución o bandas. Los valores ausentes no implican uso libre. `resolution_source=layer_text` indica una resolución extraída de la descripción o el nombre.

### Parcelas y edificios

```bash
ign parcel --lat 40.416004 --lon -3.703881
ign parcel --ref 0343601VK4704C --out parcela.geojson
ign buildings --ref 0343601VK4704C --geometry
ign buildings --bbox -3.704,40.415,-3.702,40.417 --out edificios.geojson
ign buildings --place "Puerta del Sol, Madrid" --radius 60 --limit 3
ign buildings --lat 40.4168 --lon -3.7038 --radius 100 --dry-run
```

Estas consultas usan los [servicios públicos INSPIRE de la Dirección General del Catastro](https://www.catastro.hacienda.gob.es/webinspire/index.html). Las fuentes forales de [Navarra](https://geoportal.navarra.es/es/inspire) y [País Vasco](https://www.euskadi.eus/gobierno-vasco/contenidos/documentacion/normascartograficas/es_def/documentos/Arau_Kartografikoa_Norma_Cartografica_V2022.0_es.pdf#page=52) quedan fuera de esta integración. El CLI solo devuelve información cartográfica pública. Una intersección geométrica no acredita titularidad ni delimita jurídicamente una finca.

`--ref` admite 14 caracteres o una referencia completa de 20. Solo se envían los primeros 14 al WFS. Por punto, `parcel` solicita un rectángulo pequeño, comprueba los anillos y sus huecos y devuelve las coincidencias con `point_relation` igual a `inside` o `boundary`. Un punto sobre un límite puede coincidir con más de una parcela.

Para `buildings`, el radio mide la distancia del centro a cada lado del recorte cuadrado. Admite de 1 a 1000 metros y vale 100 por defecto. El rectángulo explícito se limita a unos 4 km². Si se usa `--place`, se envía el texto a CartoCiudad. El límite de 100 entidades por defecto se aplica localmente a las respuestas recibidas. Las geometrías originales pueden sobresalir del rectángulo. Si el servicio rechaza el tamaño de la consulta, reduce la zona.

`parcel_area_m2` es la superficie de parcela y `gross_floor_area_m2` es la superficie construida bruta que comunica el servicio. Ambas se expresan en m². El uso `current_use` conserva el código original. Las plantas sobre rasante (`floors_above_ground`) y las superficies sin valor aparecen como `null`. `--geometry` incluye la huella. `--out` también guarda una FeatureCollection WGS84 en orden longitud, latitud. `--force` permite sustituir el destino tras validar la respuesta.

### Buscar vuelos y crear un atlas

```bash
ign timeline --place "Alcalá de Henares, Madrid" --radius 1200 --probe 3
ign ortho timeline --lat 42.88 --lon -8.54 --provider galicia --from 1957 --to 2003
ign timeline --bbox -3.72,40.40,-3.68,40.43 --provider madrid --provider madrid-ciudad
ign ortho --place "Alcalá de Henares, Madrid" --radius 1200 --provider madrid --layer fotosAereasHistoricas_1970-1979_orto-1975-ed50 --size 960x960 --out alcala.jpg
ign atlas --place "Alcalá de Henares, Madrid" --radius 1200 --limit 4 --out alcala.html --dry-run
ign atlas --place "Alcalá de Henares, Madrid" --radius 1200 --limit 4 --out alcala.html
```

`timeline` y su alias `ortho timeline` aceptan una dirección o municipio, un punto o una extensión WGS84. El radio es la distancia aproximada del centro a cada lado del recorte, entre 10 y 50 000 m (1000 m por defecto). Para lugares se usa el primer resultado de CartoCiudad. Comprueba `meta.stats.location` si hay homónimos. Los municipios se centran en el punto devuelto por el geocodificador.

En modo automático se usa el código de comunidad de CartoCiudad según la [tabla del INE](https://www.ine.es/daco/daco42/codmun/cod_ccaa.htm) para consultar el PNOA y las fuentes de la comunidad del centro. Para Madrid capital se añade el Ayuntamiento. Con coordenadas o rectángulo se envía el centro a geocodificación inversa a menos que especifiques proveedores. En una frontera repite `--provider` para incluir todos los que te interesen. La selección explícita sustituye a la automática. Si falla la búsqueda inversa se intenta el PNOA y se registra una advertencia.

La cronología conserva alternativas de distintos proveedores. Excluye extensiones sin intersección, conserva las desconocidas y ordena por el primer año que puede determinar. Los filtros de años son inclusivos y permiten campañas solapadas. Las capas sin año quedan al final y se omiten si hay filtros temporales. Los campos `resolution_cm`, `band` y `pnoa_mentioned` son indicios extraídos del catálogo. Una mención a PNOA no identifica un vuelo único.

Por defecto la cronología no descarga imágenes. `--probe N` prueba hasta 12 miniaturas. Por defecto el atlas pide hasta cuatro imágenes PNG de 960 píxeles de lado mayor, ajustable entre una y doce imágenes mediante `--limit`. Se eligen años distintos repartidos entre los disponibles. Para un año se prefiere una extensión que contenga la zona, después una imagen sin indicación de infrarrojo y después la menor resolución en cm/píxel declarada. GRAFCAN se excluye de las consultas múltiples de imagen. El máximo indicado por `--dry-run` cuenta operaciones lógicas antes de reintentos y redirecciones.

`meta.stats.candidates` cuenta capas candidatas, `images` cuenta peticiones de imagen y `sampled` cuenta las muestras con variación detectable. El atlas incluye solo estas últimas y detalla los descartes en `results[0].skipped`. Si no hay imágenes útiles deja intacto el destino. Abre el HTML en un navegador sin necesidad de servidor. Selecciona la referencia, cambia de vuelo, arrastra el separador o ajusta la transparencia con Superponer. El desplazamiento y el zoom se aplican a ambas imágenes. Cada PNG conserva un enlace de descarga junto a su atribución. El archivo incluye la consulta y las imágenes, por lo que puede revelar una dirección al compartirlo.

### Atlas de todos los años

```bash
ign atlas --place "Alcalá de Henares, Madrid" --radius 3000 --all-years --out alcala-completo.html
```

Con `--all-years`, el CLI solicita una imagen por capa candidata, incluidas las alternativas del mismo año. Se aplican `--from`, `--to` y los proveedores explícitos antes de las peticiones de imagen. Sin filtros temporales también se prueban las capas sin fecha. Los servicios que restringen las descargas masivas, como GRAFCAN, quedan excluidos de estas peticiones. El CLI deja de consultar un servidor si detecta un fallo de red o un bloqueo y detalla los descartes.

El modo completo es incompatible con `--limit`. Puede consumir varios minutos y producir un HTML de cientos de megabytes. Se usan ficheros temporales y escritura por bloques. En `--dry-run` los máximos de imágenes y operaciones se indican como `null` porque todavía se desconocen los catálogos. Para conocer las candidatas antes de descargar usa `ign timeline` con los mismos filtros y sin `--probe`.

- **Solo sugeridas por año** muestra la primera opción por año inicial. Se favorecen los recortes con hasta un 25 % de fondo estimado. Dentro de cada grupo se priorizan las imágenes sin indicación de infrarrojo y después el menor tamaño de píxel declarado. Los centímetros describen la fuente. El PNG del visor sigue limitado a 960 píxeles de lado mayor.
- **Ver todo** encaja el rectángulo entero en la pantalla. Resulta útil para zonas con cobertura parcial. El porcentaje de fondo cuenta píxeles transparentes o con todos los canales RGB de 254 o 255. Es una estimación visual. Se omiten las imágenes uniformes, completamente de fondo o incompatibles con la comprobación.
- Los mismos píxeles RGBA se almacenan una vez. Dentro de un año inicial se reúnen sus atribuciones y se conserva la referencia al duplicado. Se mantienen los años distintos. **Similar a** indica una correlación de al menos 0,97 entre intensidades medias de una cuadrícula de 32 × 32 de dos proveedores del mismo año. Solo se aplica a imágenes con suficiente contraste, poco fondo y sin indicación de infrarrojo. La coincidencia visual no demuestra que sea el mismo vuelo.
- En la salida JSON, `years` enumera años iniciales, `frames` contiene las vistas disponibles, `unique_images` cuenta los PNG distintos y `skipped` conserva los motivos de descarte. También puedes consultarlos al pie del visor.

### Catálogo de ortofotos

Usa `ign ortho --list-providers` sin red. Con `--provider NOMBRE --list-years` obtienes identificadores de capa. Pasa el valor de `layer` a `--layer` o `--year`. Para comparar, pasa dos identificadores del mismo proveedor a `--compare`. Cada panel mide lo indicado por `--size`. El de la izquierda corresponde al primer identificador. Los nombres de las capas pueden cambiar.

| Proveedor | Catálogo y ejemplo de identificador |
| --- | --- |
| `pnoa` (predeterminado) | [IGN](https://www.ign.es/wms/pnoa-historico?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) · `AMS_1956-1957` o `2020`. Sin año usa máxima actualidad. |
| `catalunya`, `catalunya-local` | [ICGC territorial](https://geoserveis.icgc.cat/servei/catalunya/orto-territorial/wms?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0) · `ortofoto_color_2024`. [ICGC local](https://geoserveis.icgc.cat/servei/catalunya/orto-local/wms?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0) · `orto-local-rgb-2024` |
| `euskadi` | [geoEuskadi](https://www.geo.euskadi.eus/servicios-estandar/webgeo00-content/es/) · `ORTO_1958_ARABA`, `ORTO_2025` |
| `navarra` | [SITNA / IDENA](https://idena.navarra.es/ogc/wms?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0) · `ortofoto_2500_1929`, `ortofoto_500_Pamplona_2020` |
| `andalucia-1956`, `andalucia-2020` | [IECA](https://www.ideandalucia.es/wms/ortofoto_1956-1957?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0) · `ortofotografia_1956-1957_pancromatico`. [REDIAM](https://www.juntadeandalucia.es/medioambiente/mapwms/REDIAM_Ortofoto_2020?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0) · `Ortofoto_Digital_Andalucia_Color_2020` |
| `aragon` | [ICEARAGON](https://idearagon.aragon.es/portal/directorio_ws.jsp) · `2007_zaragoza`, `1999_DGA` |
| `asturias` | [SITPA / IDEAS](https://sig.asturias.es/servicios/rest/services/Fondos) · 1956 y 1970 |
| `cantabria` | [Gobierno de Cantabria](https://geoservicios.cantabria.es/inspire/rest/services/Ortofoto_56_57/MapServer) · 1945, 1956, 1977, 2001, 2010, 2020 y 2025. El catálogo indica uso no comercial. |
| `castilla-la-mancha` | [JCCM](https://geoservicios.castillalamancha.es/arcgis/rest/services/Raster) · 13 vuelos entre 1929 y 2024. El de 1929 tiene cobertura parcial en el sureste. |
| `castilla-y-leon` | [ITACyL](https://orto.wms.itacyl.es/WMS?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) · `Ortofoto_1956`, `Ortofoto_1973-83` |
| `extremadura` | [IDEEX](https://mapas.ideex.es/CICTEX/ortoVuelo1945?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) · 1945 y 1956, visualización de detalle |
| `galicia` | [Xunta de Galicia](https://ideg.xunta.gal/servizos/services/Raster/orto_2002_2003/MapServer/WMSServer?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) · 1956 y 2002 |
| `la-rioja` | [IDERioja](https://ogc.larioja.org/ortofotos/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) · `ortofoto_1946`, `ortofoto_2023` |
| `madrid` | [Comunidad de Madrid, IDEM](https://idem.comunidad.madrid/srvimagenes2/ogc/wms/visorCartografia2?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) · `fotosAereasHistoricas_1970-1979_orto-1975-ed50` |
| `murcia`, `murcia-urbana` | [SITMurcia](https://sitmurcia.carm.es/wms-cartografia-basica) · `1928-ruizdealda-murcia` y `AlhamadeMurcia` respectivamente |
| `valencia` | [Institut Cartogràfic Valencià](https://terramapas.icv.gva.es/0202_1945AMSA0050?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities) · 1945, 1956, 2010 (provincia de Valencia), 2017, 2018, 2019, 2021, 2022, 2023 y 2024 |
| `madrid-ciudad` | [Ayuntamiento de Madrid](https://servpub.madrid.es/georaster/ORTOFOTOS_COMPLETAS/ows?service=WMS&version=1.3.0&request=GetCapabilities) · `ORTO_1927_E10000_08_10`. Ámbito municipal. WGS84 se pide como CRS:84. |
| `canarias` | [IDECanarias](https://www.idecanarias.es/listado_servicios?page=8) · 1966, 1977, 1982, 1986. GRAFCAN prohíbe el uso comercial y la descarga masiva. |
| `balears` | [IDEIB](https://ideib.caib.es/geoserveis/rest/services/imatges) · 1956, 1984, 1989, 2002, 2006, 2008, 2010, 2012, 2015, 2018 y 2021. Revisar la licencia de cada vuelo. |

En ocho proveedores el CLI reúne 51 vuelos con servicios independientes en un catálogo local basado en las extensiones declaradas el 25/12/2026. `--list-providers` los identifica con `catalog=local` y muestra los años. El selector corresponde al año inicial de cada vuelo, que puede abarcar varias campañas. Las imágenes se solicitan al servicio oficial en el momento de la descarga. Para los proveedores con `catalog=wms` el CLI consulta GetCapabilities. Un catálogo puede incluir vuelos parciales, infrarrojos o PNOA republicado. Conserva la atribución devuelta al compartir una imagen.

```bash
ign ortho --provider madrid --layer fotosAereasHistoricas_1970-1979_orto-1975-ed50 --bbox -3.38,40.47,-3.36,40.49 --out alcala.jpg
ign ortho --provider murcia --coverage --layer 1928-ruizdealda-murcia --bbox -1.14,37.98,-1.12,38.00
ign ortho --provider navarra --coverage --bbox -1.65,42.81,-1.64,42.82
ign ortho --provider navarra --coverage --layer ortofoto_500_Pamplona_2020 --bbox -1.65,42.81,-1.64,42.82
ign ortho --provider catalunya --compare ortofoto_color_2024 ortofoto_color_2025 --bbox 2.15,41.37,2.17,41.39 --out bcn.jpg
ign ortho --provider euskadi --layer ORTO_2025 --bbox -2.94,43.25,-2.93,43.26 --out bilbao.jpg --world-file
```

`--coverage` compara la zona WGS84 con rectángulos declarados por capa. Devuelve `candidate` si contienen la zona, `partial_extent` si se solapan parcialmente, `outside` si no intersectan y `unknown` si faltan datos. Añadir `--year` o `--layer` solicita una sola miniatura de 128×128, en PNG por defecto. El resultado `sampled` indica que el detector encontró variaciones. Las muestras uniformes (`uniform`) y las que el detector no puede analizar (`unchecked`, por ejemplo JPEG progresivo) devuelven `unknown`. Ninguno garantiza cobertura completa. `--list-years` no admite filtros de zona o año.

`map` y `ortho` admiten `--world-file` para crear un .pgw o .jgw con origen en el centro del primer píxel. Usa en el SIG el CRS de la respuesta. Cada fichero se publica atómicamente por separado. Los montajes comparativos carecen de una transformación espacial única.

### Direcciones, ocupación del suelo y relieve

```bash
ign geocode Bilbao --limit 3
ign geocode Bilbao --id 1600005684 --type poblacion
ign reverse --lat 40.4168 --lon -3.7038
ign landcover --lat 40.4130 --lon -3.6830
ign landcover --bbox -3.6895,40.4165,-3.6860,40.4195 --limit 10
ign landcover --bbox -3.6895,40.4165,-3.6860,40.4195 --geometry --limit 25 --out siose.geojson
ign profile --track ruta.gpx --distance 50
ign profile --track ruta.geojson --distance 100 --provenance
ign terrain --bbox -3.704,40.416,-3.703,40.418 --grid 10 --out terreno.obj
```

- [CartoCiudad](https://www.cartociudad.es/web/portal/directorio-de-servicios/geoprocesamiento) recibe el texto o las coordenadas. Las respuestas no se guardan en la caché. Con `--limit` mayor que uno, elige un candidato y resuélvelo con su identificador y tipo. Las coordenadas 0,0 de candidatos aparecen como nulas con estado `unresolved`.
- [SIOSE AR 2017](https://api-features.idee.es/collections/landcoverunit) devuelve unidades de cubierta terrestre con código y etiqueta de las 47 clases oficiales **CODIIGE** (`label`), URI, fecha y versión (la atribución oficial es `sioseAR 2016-2018 CC-BY 4.0 scne.es`; el servidor emite internamente `inspireid_namespace="ES.SCNE.CLC"`). Acepta `--bbox` (con `skipGeometry=true` por defecto si no se pide `--geometry` ni `--out`), consulta puntual `--lat --lon` (recorte de 2 m filtrado por punto con `point_relation` igual a `inside` o `boundary`) y exportación atómica GeoJSON con `--out` / `--force`. El límite es de 50 entidades y las geometrías originales pueden sobresalir de la zona consultada.
- El perfil acepta una ruta GPX o un segmento de track continuo y GeoJSON LineString directo o dentro de Feature. Usa WGS84, conserva vértices y consulta alturas oficiales en lotes de 100. Máximo 8 MB y 5000 muestras. La media y la cobertura se calculan sobre muestras. El desnivel y la pendiente máxima absoluta excluyen intervalos con datos ausentes.
- `terrain` admite OBJ y STL ASCII. Genera una superficie abierta, con origen horizontal en la esquina suroeste, ejes este y norte locales aproximados en metros y altitud original. Cada lado admite de 2 a 50 vértices y hasta un grado de extensión. Si falta alguna altura cancela la escritura. Para imprimir haría falta cerrar la base.
- `--provenance` incluye en `meta.request.requests` las operaciones de las consultas múltiples. Los bytes y tiempos se suman, la fecha es la más antigua y la URL superior corresponde a la última petición.

### Agentes

`ign describe` enumera las interfaces y `ign describe profile` muestra el esquema de entrada, las restricciones y los códigos de salida. `ign mcp --dry-run` enumera las herramientas. Configura el cliente MCP con el ejecutable `ign` del entorno y los argumentos `["mcp"]`. Durante la sesión stdout transporta JSON-RPC. Se permiten consultas sin caché, sin rutas de fichero, descargas ni escrituras. Las herramientas parcel y buildings aceptan consultas sin parámetros de fichero. La herramienta timeline admite las mismas consultas de cronología y recibe `provider` como lista. La herramienta ortho expone el catálogo y el cruce de extensiones. El campo `dry_run` permite inspeccionar peticiones.
