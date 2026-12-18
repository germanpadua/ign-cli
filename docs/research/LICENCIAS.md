# Licencias, condiciones de uso y sostenibilidad de `ign-cli`

Investigación para la eventual integración de `ign-cli` en Reforma Digital.
Fecha de consulta documental: **2026-12-15**. Sondas HTTP desde el servidor de
trabajo (Oracle Cloud): **2026-12-17**. Todas las URLs se citan con su código
HTTP y tamaño cuando se sondearon.

> Esto no es asesoramiento jurídico. Las conclusiones son una lectura de fuentes
> oficiales y de respuestas observadas; ante un uso comercial o masivo, la propia
> licencia remite a `consulta@cnig.es` (IGN) y `cartociudad@transportes.gob.es`
> (CartoCiudad).

Leyenda usada en las tablas: **VERIFIED** (comprobado con petición o texto
oficial), **PARTIAL** (indicio o cobertura incompleta), **DOCUMENTED**
(documentado por el organismo, no reproducido), **NOT FOUND** (buscado y no
localizado), **BLOCKED** (no accesible desde este entorno).

---

## 0. Resumen para decidir

| Decisión | Recomendación | Base |
| --- | --- | --- |
| Licencia del código | **MIT** | Reforma Digital es MIT; `clis/README.md` exige `LICENSE` compatible con MIT; las 6 CLIs existentes son MIT |
| Licencia de los datos IGN/CNIG | **CC BY 4.0**, se pueden redistribuir con atribución | Orden FOM/2807/2015 art. 4 y 7; `Condiciones_licenciaUso_IGN.pdf`; política de datos |
| Datos de Catastro | **No son CC BY 4.0**; no replicar ni redistribuir originales | Licencia de descarga de productos catastrales (DGC) |
| Terminar cada comando con atribución | **Obligatorio** en toda salida que use datos | Licencia IGN, punto 1 y 4; art. 7.4.b/c/d |
| Servicios web (WMS/WMTS/WFS/OGC API) | Gratuitos, **sin clave** y sin registro | Sondas 2026-12-17; `Fees: No se aplican condiciones` |
| Automatizar el Centro de Descargas | **No**: tiene reCAPTCHA v3 y detección de WebDriver | JS de `detalleArchivo`; manual de descarga masiva |
| Coste recurrente | **0 €** si se publica en GitHub + PyPI/npm | Actions gratis en repos públicos; PyPI/npm sin coste |
| Riesgo principal | Deriva de endpoints y condiciones | 2 rutas 404 observadas; art. 7.4.h permite cambiar formatos sin aviso |

---

## 1. Marco normativo: qué gobierna qué

| Norma | Qué regula | Fuente oficial | Estado |
| --- | --- | --- | --- |
| **Orden FOM/2807/2015, de 18 de diciembre** | Política de difusión pública de la información geográfica del IGN. Es la norma madre de la licencia y del uso de los servicios web | https://www.boe.es/buscar/act.php?id=BOE-A-2015-14129 (HTTP 200, 63.566 B, 2026-12-17) | VERIFIED, en vigor |
| Condiciones de licencia de uso IGN | Concreta la licencia: **CC BY 4.0** y las fórmulas de atribución | https://www.ign.es/resources/licencia/Condiciones_licenciaUso_IGN.pdf (HTTP 200) | VERIFIED |
| Página «Política de datos» del IGN | Resumen: «licencia de uso, compatible con CC-BY 4.0» | https://www.ign.es/web/politica-datos (HTTP 200) | VERIFIED |
| Página «Política de datos» del Centro de Descargas | Licencia CC BY 4.0 y datos de terceros en el CdD | https://centrodedescargas.cnig.es/CentroDescargas/politica-datos (HTTP 200) | VERIFIED |
| **Ley 14/2010 (LISIGE)** | Transposición de INSPIRE; servicios de visualización y localización gratuitos | https://www.boe.es/buscar/pdf/2010/BOE-A-2010-10707-consolidado.pdf (HTTP 200, 270.534 B, 2026-12-17) | VERIFIED |
| **Real Decreto 1545/2007** | Sistema Cartográfico Nacional; política de difusión libre | https://www.boe.es/buscar/act.php?id=BOE-A-2007-20556 (HTTP 200, 162.078 B, 2026-12-17) | VERIFIED |
| **Real Decreto 310/2021** | Estatuto del CNIG (organismo que distribuye y comercializa) | https://www.boe.es/buscar/act.php?id=BOE-A-2021-8452 (HTTP 200, 108.711 B, 2026-12-17) | VERIFIED |
| **Ley 37/2007** (RISP) | Reutilización de información del sector público y régimen sancionador (art. 11) | mencionada en la Orden, art. 8 | DOCUMENTED |
| Aviso legal de ign.es | Condiciones generales del sitio y reutilización de textos propios (RISP) | https://www.ign.es/web/info-aviso-legal (HTTP 200) | VERIFIED |

### Sobre el «Real Decreto 1551/2019»

**NOT FOUND.** No se ha localizado ningún Real Decreto 1551/2019 en el BOE ni
en las páginas de normativa del IGN relacionado con información geográfica. Las
normas que sí existen y que gobiernan la materia son las de la tabla anterior
(Orden FOM/2807/2015, RD 1545/2007, RD 310/2021, Ley 14/2010). Si el dato
procede de una nota interna, conviene corregirlo antes de publicar.

### Artículos de la Orden que más afectan a `ign-cli`

| Artículo | Contenido | Implicación |
| --- | --- | --- |
| Art. 2.1 | Enumera los productos cubiertos: geodesia, nomenclátores, BTN/BCN/MTN, **MDT200/25/5**, **PNOA**, **LiDAR**, **SIOSE y CORINE**, **CartoCiudad**, Atlas, archivo, geofísica | La licencia CC BY 4.0 cubre de forma expresa ortofotos, LiDAR, MDT, SIOSE, CORINE y CartoCiudad |
| Art. 2.3 | Excluye datos capturados por observación directa que no sean producto, y los productos del CNIG | No todo lo que aparece en una web del CNIG es automáticamente CC BY 4.0 |
| Art. 4.1 | Uso libre y gratuito si se menciona origen y propiedad | Núcleo de la licencia |
| Art. 5.2 | Servicios web, incluidos descarga, libres y gratuitos con mención | WMS/WMTS/WFS/OGC API entran |
| Art. 5.3 | Tratamientos a medida pueden generar precio público | Solo si se piden extracciones especiales |
| **Art. 7.3** | Los términos de la licencia deben estar en los metadatos (o enlazados); obtener el producto o usar el servicio supone aceptarlos | El CLI debe leer y mostrar metadatos/capabilities |
| Art. 7.4.b/c/d | Reconocer origen y propiedad; en obra derivada también; e indicar la **fecha de los datos** | Salida JSON debe llevar `attribution` y `data_date` |
| **Art. 7.4.h** | El IGN/CNIG pueden **modificar unilateralmente y sin previo aviso** los formatos de entrega | Diseño tolerante a cambios de formato; tests de contrato |
| Art. 7.4.g | El IGN no avala ni es responsable de los productos derivados | Aviso de «no oficial» y exención de garantía |
| Art. 7.5 | En coproducidos, manda el convenio de colaboración | Si un producto está coproducido, verificar su ficha |
| Art. 8 | Incumplir las condiciones se sanciona según Ley 37/2007 art. 11 | La atribución no es opcional |

---

## 2. Licencia de los datos del IGN/CNIG: CC BY 4.0 en la práctica

### 2.1 Qué permite y qué exige

Texto clave de la licencia oficial: el uso es «libre y gratuito para cualquier
propósito legítimo», «siendo la única estricta obligación la de reconocer y
mencionar el origen y propiedad de los productos y servicios (...) como del IGN»,
y se concreta en **CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/).

| Aspecto | Respuesta | Clasificación |
| --- | --- | --- |
| ¿Uso comercial? | Sí | VERIFIED (política de datos y FAQ de CartoCiudad) |
| ¿Obra derivada? | Sí; se antepone «Obra derivada de» a la fórmula | VERIFIED (licencia, punto 4) |
| ¿Redistribución de los datos, incluso dentro de otro producto? | Sí, con atribución; CC BY 4.0 no la prohíbe y la Orden habla de «difusión» y de obras derivadas | VERIFIED por lectura de la licencia; **no** hay cláusula que la restrinja |
| ¿Exclusividad? | No; licencia no exclusiva | VERIFIED (Orden art. 7.4.a) |
| ¿Subsanar el sentido o sugerir aval del IGN? | Prohibido | VERIFIED (aviso legal, RISP; CC BY 4.0) |
| ¿Garantía de exactitud o continuidad? | No; el IGN no responde de daños y no garantiza continuidad | VERIFIED (aviso legal, RISP) |
| ¿Logos y diseño del sitio? | **No se pueden reutilizar** sin autorización escrita | VERIFIED (aviso legal, «Derechos de propiedad intelectual») |

### 2.2 Fórmulas de atribución (copiar literalmente, sin normalizar)

La licencia define la estructura general y remite a la tabla de productos de
https://www.scne.es/productos.html. El Sistema Cartográfico Nacional publica un
servicio REST que devuelve las fórmulas ya formateadas (ver §5.6).

Estructura del PDF de licencia:

- Producto sin modificar: `CC-BY 4.0 <atribución de productores>`
- Producto sin modificar, forma abreviada por espacio: `CC-BY 4.0 scne.es <fecha>`
- Obra derivada: `Obra derivada de <producto> <fecha> CC-BY 4.0 <atribución>`

**Fórmulas verificadas** (respuestas 200 de `getReconocimiento.php`, 2026-12-17;
copia en `samples/scne_reconocimiento.json`):

| Producto (productKey) | Atribución recomendada (nivel 1) | Variante con lista de productores |
| --- | --- | --- |
| PNOA 2004 (194) | `PNOA 2004 CC-BY 4.0 scne.es` | `PNOA 2004 CC-BY 4.0 Instituto Geográfico Nacional, Comunidades autónomas y O.A. Centro Nacional de Información Geográfica` |
| PNOA 2025 (metadato CSW) | `PNOA 2025 CC-BY 4.0 scne.es` | Créditos: IGN, FEGA, CNIG, SCN |
| LiDAR-PNOA 3.ª cobertura (167) | `LiDAR-PNOA-cob3 2022-2025 CC-BY 4.0 scne.es` | `LiDAR-PNOA-cob3 2022-2025 CC-BY 4.0 Instituto Geográfico Nacional, Dirección General de Catastro, Fondo Español de Garantía Agraria, Comunidades autónomas, O.A. Centro Nacional de Información Geográfica, Unión Europea, Entidad Pública Empresarial Aeropuertos Españoles y Navegación Aérea y Dirección General de Bosques y Desertificación` |
| MDT25 2.ª cobertura (168) | `MDT25-cob2 2015-2021 CC-BY 4.0 scne.es` | `MDT25-cob2 2015-2021 CC-BY 4.0 Fuentes de datos, Fondo Español de Garantía Agraria y Comunidades autónomas` |
| MDT05 1.ª cobertura (33) | `MDT05-cob1 2008-2015 CC-BY 4.0 scne.es` | `MDT05-cob1 2008-2015 CC-BY 4.0 Instituto Geográfico Nacional, Fondo Español de Garantía Agraria y Comunidades autónomas` |
| MDS05 (42) | `MDS05 2008-2015 CC-BY 4.0 scne.es` | `MDS05 2008-2015 CC-BY 4.0 Instituto Geográfico Nacional, Dirección General de Catastro, Fondo Español de Garantía Agraria, Comunidades autónomas y O.A. Centro Nacional de Información Geográfica` |
| SIOSE 2005 (89) | `SIOSE 2005 CC-BY 4.0 scne.es` | Lista larga de productores (IGN, Ministerios, CCAA…) |
| CORINE Land Cover 1990 (93) | `CLC 1990 CC-BY 4.0 scne.es` | Lista larga de productores y universidades |
| CartoCiudad (98) | `CartoCiudad CC-BY 4.0 scne.es` (el servicio devuelve dos espacios) | Lista larga de ayuntamientos, Correos, Gobiernos… |
| CartoCiudad (FAQ) | `CC BY 4.0 www.scne.es/productos.html#CartoCiudad` | — |

Notas de atribución (licencia, considerandos 1-4):

- Puede usarse la URL, el nombre genérico del conjunto de productores o una
  variante; cuando sea posible, el texto debe ser hiperenlace a `scne.es`.
- En productos coproducidos de ámbito íntegramente autonómico se prefiere la
  variante 2, sin mencionar al resto de CCAA.
- La atribución debe verse «a pie de mapa, imagen, presentación o ventana de
  visualización»; si no es posible, en leyendas, tablas de contenidos o créditos.
- Si se genera un **nuevo conjunto de datos**, la atribución va también en
  metadatos: `abstract`, `lineage` y `AccessConstraints`.
- Si se genera un **nuevo servicio web**, también en `GetCapabilities`
  (`otherConstraints`, `Abstract`).

### 2.3 Servicios: los términos están en la propia respuesta

La licencia de uso de datos y la Orden (art. 7.3) dicen que los términos están
en los metadatos del servicio. Verificado en los `GetCapabilities`:

| Servicio | `ows:Fees` | `ows:AccessConstraints` | HTTP / tamaño |
| --- | --- | --- | --- |
| WMS `https://www.ign.es/wms-inspire/ign-base` | `No se aplican condiciones` | `CC BY 4.0 scne.es` | 200 / 32.315 B |
| WMTS `https://www.ign.es/wmts/pnoa-ma` | `No se aplican condiciones` | `CC BY 4.0 scne.es` | 200 / 116.001 B |

Metadato INSPIRE de PNOA 2025 (CSW, HTTP 200, 47.539 B):

- `gmd:otherConstraints`: «Sin limitaciones al acceso público», «No se aplican
  condiciones de acceso y uso», **«PNOA 2025 CC-BY 4.0 scne.es»**.
- `gmd:credit`: Instituto Geográfico Nacional; Fondo Español de Garantía
  Agraria; O.A. Centro Nacional de Información Geográfica; Sistema Cartográfico
  Nacional.

Conclusión: **para servicios, la fórmula se toma de `AccessConstraints` o de los
datos acoplados**, y no debe inventarse una cadena distinta.

### 2.4 Redistribución: qué significa para `ign-cli`

| Actividad | ¿Permitida? | Condición |
| --- | --- | --- |
| Mostrar datos IGN en la salida del CLI | Sí | Atribución visible + fecha de datos |
| Incluir un GeoJSON/CSV derivado en el repo (`samples/`) | Sí, si es pequeño y con atribución | CC BY 4.0; no relicenciar como MIT |
| Reenviar teselas o ficheros IGN desde un servidor propio | Posible, pero **no recomendado** | Atribución, no abusar, y riesgo de convertirse en espejo no deseado |
| Replicar un producto completo (p. ej. LiDAR nacional) | Sí por licencia, pero es inviable en coste y cortesía | Mejor enlazar al CdD; no hay espejos oficiales |
| Automatizar descargas del CdD | **No** | reCAPTCHA v3 + detección de WebDriver (§4.2) |
| Redistribuir textos de las webs del IGN | Sí, con condiciones RISP | Citar fuente, fecha de última actualización, no desnaturalizar, no sugerir apoyo |
| Usar el logotipo del IGN o el diseño del portal | **No** | Aviso legal, propiedad intelectual e industrial |

---

## 3. Diferencias de licencia por dataset

| Dataset | Licencia | ¿Redistribuir? | Atribución / condiciones | Clasificación |
| --- | --- | --- | --- | --- |
| **Ortofotos PNOA** (y ortoimágenes) | CC BY 4.0 | Sí | `PNOA <año> CC-BY 4.0 scne.es`; coproducido con CCAA, FEGA y CNIG | VERIFIED (SCNE + CSW) |
| **LiDAR PNOA** (nubes .laz) | CC BY 4.0 | Sí | `LiDAR-PNOA-cob3 2022-2025 CC-BY 4.0 scne.es`; el metadato de la ficha incluye la lista de productores | VERIFIED |
| **MDT / MDS** (MDT200/25/5, MDS02/05) | CC BY 4.0 | Sí | `MDT25-cob2 2015-2021 CC-BY 4.0 scne.es`; MDT y MDS citan Catastro y FEGA como productores, pero la licencia IGN es CC BY 4.0 | VERIFIED |
| **SIOSE / SIOSE AR** | CC BY 4.0 | Sí | `SIOSE 2005 CC-BY 4.0 scne.es` | VERIFIED (2005); SIOSE AR: DOCUMENTED |
| **CORINE Land Cover (España)** | CC BY 4.0 en la ficha del CNIG; el dato paneuropeo es EEA/Copernicus | Sí | `CLC 1990 CC-BY 4.0 scne.es` si se toma del CNIG; si se toma de la EEA: indicar EEA como fuente y no distorsionar | VERIFIED (CNIG); EEA legal notice: VERIFIED |
| **CartoCiudad** (geocoder, WMS, WFS, OGC API) | CC BY 4.0 | Sí | `CC BY 4.0 www.scne.es/productos.html#CartoCiudad`; servicios «libres y gratuitos para cualquier uso, comercial o no» | VERIFIED (FAQ + PDF de servicios, 09-12-2026) |
| **CartoCiudad: capas de origen catastral** (manzanas catastrales, referencias) | Depende de la fuente | **No** en bloque | Proceden de DGC, Gobierno Vasco y Gobierno de Navarra; aplican sus condiciones | PARTIAL (FAQ dice la procedencia; no hay licencia conjunta publicada) |
| **Catastro** (DGC, Ministerio de Hacienda) | **Licencia propia**, no CC BY | **No** los originales | No se autoriza uso público ni comercialización del original; no se autoriza difundir por Internet el original descargado sin transformar; derivados sí, citando DGC y **fecha de acceso**; licencia de 10 años | VERIFIED (licencia de descarga) |
| **Datos de terceros en el CdD** | CC BY 4.0 según el CdD | Sí, con atribución | «Los datos del Centro de Descargas no generados por el IGN y CNIG están sujetos a una licencia CC-BY 4.0»; en coproducidos manda el convenio (art. 7.5) | VERIFIED (política del CdD) |
| **Textos e imágenes de las webs del IGN** | RISP (no CC BY) | Sí, con condiciones | Citar fuente y fecha de actualización, no desnaturalizar, no sugerir patrocinio, conservar metadatos | VERIFIED (aviso legal) |
| **Logotipos, marcas, diseño y código de las webs** | Reservados | **No** | Autorización escrita del IGN/CNIG | VERIFIED (aviso legal) |

### 3.1 Catastro: el caso que más condiciona el diseño

Fuente: https://www.catastro.hacienda.gob.es/pdf/ovc/licdescargaES.pdf (HTTP 200)
y https://www.catastro.hacienda.gob.es/ayuda/condicionesuso.htm (HTTP 200).

| Cláusula | Contenido | Consecuencia para `ign-cli` |
| --- | --- | --- |
| 5 | «No se autoriza el uso público ni la comercialización de la información catastral original» | No ofrecer un comando que devuelva datos catastrales originales como propios |
| 6 | Se autoriza el uso público, incluido comercial, de información **transformada** (obra diferente) | Se puede analizar, agregar, calcular, pero no volcar el original |
| 7 | El producto derivado no puede suplantar al Catastro ni llamarse «cartografía catastral» | No usar esos nombres en la salida |
| 8 | «En ningún caso se autoriza a que la información catastral original descargada y no transformada pueda ser difundida a través de Internet» | **No** cachear ni servir capas catastrales originales |
| 9-10 | La difusión por interoperabilidad se hace enlazando a la Sede Electrónica | Enlazar a `sedecatastro.gob.es`, no replicar |
| 12 | Citar como fuente a la DGC y **la fecha en que se accedió** al producto | Campos `source` y `accessed_at` en la salida |
| 13 | Licencia de 10 años | Guardar fecha de descarga en caché |

Además, Reforma Digital **ya tiene** un servidor MCP de Catastro
(`packages/mcp/src/catastro.ts`, consulta a `ovc.catastro.meh.es`, sin clave).
Para `ign-cli` esto es a la vez un aviso de **solape** y un precedente de cómo
se cita la fuente: «Fuente: Dirección General del Catastro, Sede Electrónica del
Catastro (sedecatastro.gob.es), datos no protegidos».

### 3.2 CORINE y Copernicus

- **Vía CNIG**: la ficha y el reconocimiento del SCNE dan `CLC <año> CC-BY 4.0
  scne.es`; el dato nacional se publica como CC BY 4.0.
- **Vía europea (EEA)**: el aviso legal de la AEE
  (https://www.eea.europa.eu/en/legal-notice, actualizado 2026-07-02) dice que
  los materiales de la EEA se publican bajo licencia CC-BY, con atribución y sin
  distorsionar el mensaje; el contenido de terceros se excluye.
- **Copernicus Land Monitoring Service**: acceso «full, open and free»
  (https://land.copernicus.eu/en/data-policy); condiciones: informar de la
  fuente, declarar modificaciones y no sugerir aval de la UE.
- Si el CLI descarga CLC desde el CNIG, usar la fórmula del SCNE. Si lo hace
  desde la EEA/Copernicus, usar la mención a la EEA/Copernicus. No mezclar.

### 3.3 Productos coproducidos

La Orden (art. 7.5) dice que en los coproducidos con otras instituciones «el
Convenio que regule esa colaboración establecerá la política de licencias». En
la práctica el CdD publica una licencia CC BY 4.0 y cita a los coproductores
(por ejemplo, LiDAR incluye a la DGC, FEGA, CCAA, CNIG, UE, AENA y DGBD). Por
tanto:

- Se puede usar la licencia CC BY 4.0 que muestra la ficha, pero conviene
  copiar la **fórmula literal del producto**, no solo `scne.es`.
- Antes de redistribuir un producto coproducido que no sea de los listados en
  el art. 2.1, comprobar su ficha y metadatos.

---

## 4. Acceso automatizado: servicios, términos y límites

### 4.1 Servicios comprobados (2026-12-17, UA `ign-cli-research/0.1 (probe)`)

| Servicio | URL base | Estándar | Clave / registro | HTTP y tamaño | Licencia / término visible | Clasificación |
| --- | --- | --- | --- | --- | --- | --- |
| WMS nodo IDE IGN | https://www.ign.es/wms-inspire/ign-base | WMS 1.3.0 | No | 200 / 32.315 B (capabilities); GetMap 200 / 76.442 B PNG 256×256 | `Fees: No se aplican condiciones`; `AccessConstraints: CC BY 4.0 scne.es` | VERIFIED |
| WMS MDT | https://servicios.idee.es/wms-inspire/mdt | WMS | No | DOCUMENTED (directorio oficial) | — | DOCUMENTED |
| WMTS PNOA | https://www.ign.es/wmts/pnoa-ma | WMTS 1.0.0 | No | 200 / 116.001 B; GetTile 200 / 16.914 B JPEG | `Fees: No se aplican condiciones`; `AccessConstraints: CC BY 4.0 scne.es` | VERIFIED |
| WFS redes geodésicas | https://www.ign.es/wfs/redes-geodesicas | WFS 2.0 | No | DOCUMENTED (directorio oficial) | — | DOCUMENTED |
| OGC API Features IGN | https://api-features.ign.es | OGC API Features (pygeoapi 0.20.0) | No | 200 / 3.140 B (landing); 200 / 75.871 B (11 colecciones); 200 / 6.385 B (1 item) | Política CC BY 4.0; metadatos del catálogo datos.gob.es: «Creative commons atribución 4.0 internacional» | VERIFIED |
| OGC API Coverages | https://api-coverages.idee.es | OGC API Coverages | No | 200 / 138.705 B | Política CC BY 4.0 | VERIFIED |
| OGC API Processes | https://api-processes.idee.es | OGC API Processes | No | 200 (ver `NOTAS_ORQUESTADOR.md`) | Política CC BY 4.0 | VERIFIED (equipo) |
| Geocoder CartoCiudad | https://www.cartociudad.es/geocoder/api/geocoder/candidates | REST | No | 200 / 8.921 B | CC BY 4.0 SCNE; uso libre, comercial o no | VERIFIED |
| ATOM (descarga INSPIRE) | https://www.ign.es/atom/ds.es.xml | ATOM/OpenSearch | No | 200 / 19.662 B (3 series) | CC BY 4.0 | VERIFIED |
| Catálogo CSW | https://www.idee.es/csw-inspire-idee/srv/spa/csw | CSW 2.0.2 | No | 200 / 47.539 B (PNOA 2025) | Metadatos con licencia | VERIFIED |
| Centro de Descargas | https://centrodedescargas.cnig.es/CentroDescargas/ | HTML + app Java | Registro opcional; obligatorio si >20 productos en cesta | 200 / 72.063 B (home); ficha 200 / 229.509 B | CC BY 4.0; anti-bot | VERIFIED, **no automatizable** |

Cabeceras observadas:

- `www.ign.es`: `server: cloudflare`, `cache-control: public, max-age=14400`,
  `access-control-allow-origin: *` (WMS). Es decir, hay CDN y caché de 4 h en
  capabilities.
- `api-features.ign.es`: `server: gunicorn`, `X-Powered-By: pygeoapi 0.20.0`,
  `Access-Control-Allow-Origin: *`. Sin Cloudflare delante en la respuesta.
- `www.cartociudad.es`: `Access-Control-Allow-Origin: *`.
- `centrodedescargas.cnig.es`: `Server: nginx/1.31.10`.
- **No se observaron** cabeceras `Retry-After`, `X-RateLimit-*` ni `429` en las
  peticiones puntuales realizadas.

### 4.2 Centro de Descargas: no es una API

Hechos verificados en el HTML de `detalleArchivo?sec=12991409` (2026-12-17):

1. La descarga directa dispara un formulario `POST descargaDir` con un campo
   oculto `navSignature` que se rellena por JavaScript.
2. El JS incluye **reCAPTCHA v3** (`recaptcha/api.js?render=...`).
3. El JS declara `validarFormularioHumano()`: detecta `navigator.webdriver` y
   marcas de Selenium/ChromeDriver; si detecta automatización escribe
   `BOT_DETECTED` (y el backend lo trata como bot); si no, `HUMAN_CONFIRMED`.
4. El manual oficial de descarga masiva
   (https://centrodedescargas.cnig.es/CentroDescargas/txtInfoDesc/ManualDescargaAutomatica_ES.pdf,
   versión 1.14, 24-09-2026) dice que **sin registro solo se permite una descarga
   de como máximo 20 productos** en la cesta, y que la descarga masiva se hace
   con la aplicación **Open Web Start (Java 17)** mediante un `.jnlp`.

Consecuencia de diseño: `ign-cli` **no debe** intentar automatizar el CdD, ni
con navegador headless, ni firmando campos, ni pidiendo `.jnlp`. Para datos
masivos, el camino es documentar el flujo manual (o dejar que la persona use su
navegador) y para consultas usar WMS/WMTS/WFS/OGC API. Esto encaja con la regla
de la investigación «sin eludir controles».

### 4.3 Límites publicados y no publicados

| Límite | ¿Oficial? | Detalle | Fuente |
| --- | --- | --- | --- |
| Peticiones máximas por IP/segundo en IGN | **NO PUBLICADO** | No aparece en aviso legal, política de datos, licencia, FAQ ni capabilities | Búsqueda 2026-12-17 |
| Uso que perjudique al servicio | Sí, prohibido genéricamente | «no se permite cualquier actuación en perjuicio del IGN, del CNIG o terceros» | Aviso legal |
| Cesta del CdD | Sí | 20 productos sin registro; registro para más | Manual de descarga masiva |
| Descarga masiva del CdD | Sí | Solo Open Web Start (Java) | Manual |
| Anti-bot del CdD | Sí | reCAPTCHA v3 + detección de WebDriver | JS de la ficha |
| Catastro: servicios interactivos | Sí (no es IGN, pero aplica al MCP Catastro) | «no pueden utilizarse para descargas masivas, ni por procesos automáticos o semiautomáticos»; bloqueo de IP **10 días** al superar un número de peticiones; penalización de tiempo de respuesta | https://www.catastro.hacienda.gob.es/ayuda/condicionesuso.htm |
| Cambios de formato sin aviso | Sí | Art. 7.4.h de la Orden | BOE |
| Continuidad del servicio | No garantizada | «no garantizan la continuidad (...) ni en contenido ni en forma» | Aviso legal, RISP |

**Clasificación**: límites numéricos de IGN/CNIG = **PARTIAL** (no hay cifra
oficial). La ausencia de cifra no significa que no haya control: significa que
el CLI debe aplicar cortesía por su cuenta.

### 4.4 Política de cortesía recomendada (decisión de ingeniería, no norma)

| Parámetro | Recomendación | Por qué |
| --- | --- | --- |
| Concurrencia | 1 petición a la vez por proceso | Evitar ráfagas y el patrón que penaliza el Catastro |
| Intervalo mínimo | 500 ms entre peticiones; 1 s en geocoder | Suficiente para uso interactivo humano |
| Timeout | 20-30 s (el `packages/mcp` existente usa 20 s) | Coherente con Reforma Digital |
| User-Agent | `ign-cli/<versión> (<url>)` | Trazabilidad si el IGN contacta |
| Reintentos | 3 con backoff 1/2/4 s solo en 429, 5xx y timeout; nunca en 4xx | No insistir contra un bloqueo |
| Tamaño por consulta | `limit` explícito y pequeño en Features; `COUNT` en WFS; teselas sueltas | Evitar descargas accidentales |
| Captcha / registro | No automatizar; explicar el flujo manual | §4.2 |
| Caché | Capabilities 24 h; teselas 30 días; respuestas de geocoder 0 | Cortesía y rendimiento |
| Descargas masivas | Fuera de alcance; enlazar al CdD | Licencia y anti-bot |

### 4.5 Quién usa estos servicios

No existe (búsqueda 2026-12-17) un directorio oficial de consumidores. Indicios
oficiales de uso:

- Los **visualizadores del IGN/CNIG y el geoportal de la IDEE** consumen los
  servicios publicados en el directorio
  (https://www.ign.es/web/ide-area-nodo-ide-ign, HTTP 200).
- Existe un **complemento QGIS de CartoCiudad** mencionado en la FAQ oficial.
- El nodo IDE publica WMS/WMTS/XZY/WFS/ATOM/OGC API para reutilización general.

Clasificación: **PARTIAL**. Lo relevante para la licencia es que no hay
restricción por tipo de usuario: cualquiera puede usar los servicios sin
registro, con atribución.

---

## 5. Costes

| Recurso | Coste | ¿Clave? | ¿Cuenta? | Evidencia |
| --- | --- | --- | --- | --- |
| WMS / WMTS / WFS / OGC API / CSW / ATOM | 0 € | No | No | Sondas 2026-12-17 con HTTP 200 sin credenciales |
| Geocoder y WFS de CartoCiudad | 0 € | No | No | Sonda 200; FAQ y PDF de servicios |
| Centro de Descargas | 0 € | No | Opcional; obligatoria para >20 productos | Manual de descarga masiva; política de datos |
| Extracciones a medida | **Precio público** | — | Solicitud | Orden art. 5.3; política de datos del CdD |
| GitHub (repo, issues, Pages, Releases) | 0 € en público | — | Cuenta GitHub | Plan free |
| GitHub Actions (runners estándar) | **0 € en repositorios públicos** | — | Cuenta GitHub | https://docs.github.com/en/billing/concepts/product-billing/github-actions |
| PyPI (publicación) | 0 € | No con Trusted Publishing (OIDC) | Cuenta PyPI | https://docs.pypi.org/trusted-publishers/ |
| npm (publicación) | 0 € | Token de publicación | Cuenta npm | Recomendación; no verificado en esta ronda |
| Donaciones | 0 € de coste fijo; ingreso variable | — | Cuenta de la plataforma | Recomendación |
| Servidor / base de datos / CDN propio | **No necesario** | — | — | Los datos viven en el IGN/CNIG |

Disponibilidad de nombres (sonda 2026-12-17):

| Registro | Paquete | HTTP | Lectura |
| --- | --- | --- | --- |
| PyPI | `ign-cli` | 404 | **Libre** |
| PyPI | `ign` | 200 | Ocupado (no usar) |
| npm | `ign-cli` | 404 | **Libre** |
| npm | `ign-cli-spain` | 404 | Libre |

Recomendación: reservar `ign-cli` en PyPI y npm antes de anunciar el proyecto,
para evitar squatting. No publicar nada todavía (regla de la investigación).

---

## 6. Licencia del código de `ign-cli`

### 6.1 Comparación

| Opción | ¿Compatible con Reforma Digital (MIT)? | Pros | Contras | Veredicto |
| --- | --- | --- | --- | --- |
| **MIT** | Sí; es la licencia del monorepo y el requisito de `clis/README.md` | Máxima simplicidad; igual que las 6 CLIs existentes; permite a cualquiera portar o empaquetar el MCP | Sin cláusula de patentes | **RECOMENDADA** |
| Apache-2.0 | Sí (compatible con MIT) | Cláusula de patentes y NOTICE | Añade fricción documental; innecesaria aquí | Válida, no preferida |
| BSD-3-Clause | Sí | Sencilla | Igual que MIT sin ventaja; rompe la uniformidad del monorepo | No recomendada |
| AGPL-3.0 | **No** (el requisito del repo es licencia compatible con MIT; el copyleft fuerte condiciona el uso integrado) | Protege contra servicios cerrados | Contrato de licencia pesado para consumidores y para el MCP web; incompatible con la línea del monorepo | **Descartar** |
| Dual MIT/AGPL | No cumple el requisito de forma simple | — | Ambigüedad para colaboradores | Descartar |
| CC BY para el código | No es una licencia de software | — | Sin concesión de patentes ni de marcas; ambigua | Descartar |

### 6.2 Estructura de ficheros recomendada

| Fichero | Contenido | Licencia |
| --- | --- | --- |
| `LICENSE` | Texto MIT, `Copyright (c) 2026 ign-cli contributors` | MIT |
| `NOTICE` | «El código es MIT. Los datos que el CLI consulta o muestra son propiedad del IGN/CNIG y se usan bajo CC BY 4.0; no se rigen por MIT» + lista de fuentes | Informativo |
| `LICENSES/DATA-CC-BY-4.0.md` | Atribuciones por producto y enlace a `Condiciones_licenciaUso_IGN.pdf` | Documental |
| `samples/README.md` | Cada muestra con su fórmula de atribución y fecha de datos; datos bajo CC BY 4.0, no MIT | CC BY 4.0 |
| Cabeceras SPDX en `.py`/`.ts` | `SPDX-License-Identifier: MIT` | MIT |
| `README.md` | Sección «Licencia», «Datos» y «Proyecto no oficial» | — |

Reglas:

- **No** relicenciar datos IGN como MIT. Un `samples/*.json` derivado de datos
  IGN es CC BY 4.0 y debe citar la atribución.
- Si se copian textos de las webs del IGN (no datos), aplicar RISP: fuente y
  fecha de actualización.
- Añadir `CITATION.cff` si se quiere facilitar la citación académica.
- Herramienta opcional: `reuse lint` (REUSE) para comprobar SPDX.

### 6.3 Marca y «no oficial»

| Riesgo | Mitigación |
| --- | --- |
| El nombre `ign-cli` puede sugerir afiliación con el IGN | Nota visible: «Proyecto comunitario, no oficial, no afiliado al IGN, CNIG ni al Sistema Cartográfico Nacional» |
| Uso del logotipo del IGN | No incluirlo; ni en README ni en capturas ornamentales |
| Implicar patrocinio o aval | Prohibido por CC BY 4.0 y por el aviso legal; redactar el README en consecuencia |
| Confusión con «cartografía oficial» | No llamar a las salidas «cartografía catastral» ni «información catastral» (licencia Catastro, cláusula 7) |

Si se quiere una respuesta oficial sobre el nombre, el canal que la propia
licencia indica es `consulta@cnig.es`.

---

## 7. Sostenibilidad sin infraestructura propia

| Necesidad | Servicio gratuito | Requisito | Coste | Notas |
| --- | --- | --- | --- | --- |
| Código, issues, PRs | GitHub público | Cuenta | 0 € | — |
| CI (lint, tests, contrato) | GitHub Actions | Workflow en el repo | 0 € | Runners estándar gratis en repos públicos (doc de billing, 2026-12-17) |
| Publicar en Python | PyPI + **Trusted Publishing (OIDC)** | Configurar el publisher en PyPI | 0 € | Sin token de larga duración; token efímero de 15 min |
| Publicar en Node | npm | Cuenta y token | 0 € | Opcional; `ign-cli` libre (404) |
| Binarios / notas | GitHub Releases | Tag | 0 € | Fuente de verdad del changelog |
| Documentación | README + GitHub Pages | — | 0 € | Sin dominio propio |
| Chequeo de deriva | Actions `schedule` semanal | — | 0 € | Cuidado: se desactiva tras 60 días sin actividad (ver abajo) |
| Soporte | Issues y Discussions | — | 0 € | Plantillas de issue |
| Donaciones | GitHub Sponsors / Open Collective / Ko-fi | Elegibilidad y cuenta | 0 € fijo | Variable; no condicionar licencia ni datos |

### 7.1 Trampas conocidas de los servicios gratuitos

- **Scheduled workflows desactivados**: en un repo público, GitHub desactiva
  los workflows programados cuando no hay actividad en **60 días**
  (https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows).
  Mitigación: añadir `workflow_dispatch`, ejecutar el chequeo también en cada
  release, y no depender del cron como única alarma.
- **Condiciones de uso de Actions**: no usar Actions para actividad ajena al
  proyecto. Un chequeo semanal de contrato del propio proyecto sí lo es.
- **Límites de Actions**: matriz de 256 jobs, 1500 eventos/10 s por repo, etc.
  (https://docs.github.com/en/actions/reference/limits). No afectan a este uso.
- **Fork**: los workflows programados se desactivan por defecto en forks.
- **Dependabot**: ya usado en Reforma Digital para submódulos; sirve igual para
  dependencias del CLI.

### 7.2 Sin servidores, sin secretos

- No hay base de datos: la caché es local (`~/.cache/ign-cli/`), borrable.
- No hay API keys que rotar: nada que filtrar en logs.
- El único secreto posible es el publisher de PyPI, que con OIDC no existe como
  secreto almacenado.
- El MCP, si se añade, puede vivir dentro del propio CLI (`ign-cli mcp` por
  stdio), que es la vía preferida por `clis/README.md`, sin despliegue adicional.

---

## 8. Mantenimiento, versionado, deprecación y deriva

### 8.1 Versionado y changelog

| Tema | Regla propuesta |
| --- | --- |
| Esquema | SemVer 2.0.0; `0.y.z` mientras no haya CLI estable |
| Changelog | `CHANGELOG.md` tipo Keep a Changelog (Añadido, Cambiado, Obsoleto, Eliminado, Corregido, Seguridad) |
| Compatibilidad de JSON | Campos aditivos en minor; renombrados solo en major |
| Códigos de salida | Estables y documentados; no cambiarlos en minor |
| Deprecación | Aviso en stderr + campo `"deprecated": true` + `"removal": "x.0.0"` en el JSON; mantener un minor completo |
| Versión de datos | Incluir `dataset`, `data_date` y `attribution` en cada respuesta |
| Contacto | `SECURITY.md` para vulnerabilidades; issue de bug con plantilla |

### 8.2 Tests de contrato contra los servicios

Objetivo: detectar deriva sin golpear los servicios. Un check por servicio,
secuencial, con caché y fixtures pequeños.

| Check | Qué valida | Ejemplo |
| --- | --- | --- |
| Disponibilidad | HTTP 200 y `Content-Type` correcto | WMS capabilities `text/xml`; API-Features `application/json` |
| Términos | `ows:Fees` y `ows:AccessConstraints` contienen `No se aplican condiciones` y `CC BY 4.0` | WMS ign-base; WMTS pnoa-ma |
| Catálogo de capas | Las capas usadas por el CLI existen en `GetCapabilities` | `IGNBaseTodo` (WMS); capa PNOA (WMTS) |
| Colecciones | Los ids esperados siguen en `/collections` | 11 colecciones de `api-features.ign.es` |
| Esquema JSON | Campos mínimos de la respuesta | Geocoder: `id`, `province`, `muni`, `address`, `geom` |
| Atribución | Fórmula esperada para el producto | `getReconocimiento.php` de SCNE |
| Errores | Un parámetro inválido sigue dando 4xx y no 5xx | `limit=0` |

Reglas para los fixtures: guardar solo fragmentos mínimos (<5 KB), con fecha,
URL y HTTP; las diferencias de fecha/año/versión se normalizan antes de
comparar; el test falla pero **no** actualiza el fixture automáticamente (la
actualización es una PR revisada).

### 8.3 Chequeo de deriva con cron ligero

| Aspecto | Diseño |
| --- | --- |
| Frecuencia | Semanal (lunes) + `workflow_dispatch` + en cada release |
| Presupuesto de peticiones | 6-10 peticiones GET totales, secuenciales, con 1 s de espera |
| Qué escribe | `STATUS.md` o issue con tabla (URL, HTTP, bytes, tiempo) y diff de atribución/capas |
| Qué no hace | Descargar ficheros, recorrer teselas, hacer geocodificaciones masivas |
| Alarmas | Issue con etiqueta `deriva` y mención al `CODEOWNERS` |
| Coste | 0 €; pocos segundos de runner |
| Fallback si el cron se desactiva | El mismo chequeo corre en `pull_request` y en `release` |

### 8.4 Caché, espejos y alternativas

| Problema | Mitigación | Notas |
| --- | --- | --- |
| Capabilities lentas o cambiantes | Caché 24 h en disco; revalidar con `ETag`/`Last-Modified` si existe | Observado `max-age=14400` en `www.ign.es` |
| Teselas repetidas | Caché 30 días por clave `z/x/y` y capa | Respetar atribución al mostrarlas |
| Geocoder | Sin caché persistente; opcional 60 s en memoria | Evitar datos obsoletos de direcciones |
| Host caído o 404 | Orden de fallback: `www.ign.es` → `servicios.idee.es`; `api-features.ign.es` → `api-features.idee.es` | Verificado que ambos nodos publican servicios |
| Endpoint desaparece | Error accionable con URL, código y enlace a la documentación; sin bucles de reintento | No ocultar el fallo |
| Descarga masiva | No hay espejo oficial; documentar el flujo manual del CdD | Alternativa para CLC: EEA/Copernicus |
| Cambio de formato | Adaptadores por formato y tests de contrato; no confiar en el orden de campos | Art. 7.4.h lo permite |

**Evidencia de que la deriva existe** (sondas 2026-12-17):

| URL probada | Resultado | URL correcta según directorio oficial |
| --- | --- | --- |
| https://www.ign.es/wms-inspire/mdt?SERVICE=WMS&REQUEST=GetCapabilities | **404** (213 B) | https://servicios.idee.es/wms-inspire/mdt |
| https://www.ign.es/wfs-inspire/redes-geodesicas?SERVICE=WFS&REQUEST=GetCapabilities | **404** (1.017 B, error de Tomcat) | https://www.ign.es/wfs/redes-geodesicas |

Ambos fallos son consecuencia de asumir el host o el prefijo: el directorio de
la IDEE lista `servicios.idee.es` para el WMS de MDT y `www.ign.es/wfs/` para
redes geodésicas. El CLI debe construir los endpoints desde una tabla
versionada, no desde plantillas con un host único.

### 8.5 Cómo se aborda un cambio de endpoint

1. El test de contrato falla en CI o en el cron.
2. Se comprueba el directorio oficial `https://www.ign.es/web/ide-area-nodo-ide-ign`
   y, si existe, el nodo espejo.
3. Si hay endpoint nuevo: se añade a la tabla de endpoints y se prueba contra él.
4. Si no hay sustituto: se abre issue, se marca el comando como no disponible en
   el changelog y se devuelve un error claro. La eliminación del comando se
   hace en una major.
5. Se documenta en `docs/LICENCIAS.md` (esta tabla) la fecha y el cambio.

---

## 9. Riesgos y mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación | Detección |
| --- | --- | --- | --- | --- |
| Cambio de ruta o host | Media (2 casos observados) | Alto | Tabla de endpoints + fallback + tests | CI y cron |
| Cambio de formato de datos | Media (permitido sin aviso) | Medio | Adaptadores tolerantes; validar y no confiar en orden | Tests con fixtures |
| Bloqueo de IP de datacenter | Observado antes en el CdD | Medio | Documentarlo como limitación; no eludir; reintentar con backoff; uso desde la máquina del usuario | Errores 403/429 visibles |
| Anti-bot del CdD | Alta | Medio | No automatizar; flujo manual documentado | — |
| Límite de 20 productos sin registro | Alta | Bajo | Avisar antes de construir la cesta | Manual del CdD |
| Licencia de Catastro mal aplicada | Media | Alto | No replicar; solo consulta en vivo; citar DGC y fecha | Revisión de PR |
| Cambio de licencia o de condiciones | Baja | Alto | `licenses` command con fecha de consulta; monitorizar política de datos | Chequeo semanal del texto |
| Pérdida de continuidad del servicio | Baja | Medio | Errores claros; caché local; no prometer SLA | Cron |
| Un solo mantenedor | Media | Medio | MIT permite forks; documentar release y arquitectura | — |
| Cron desactivado a los 60 días | Alta si el repo se enfría | Bajo | `workflow_dispatch` y check en release | Aviso de Actions |
| Nombre del paquete ocupado | Baja | Medio | Reservar `ign-cli` pronto | Sonda 404 |
| Confusión de marca (IGN) | Media | Medio | Descargo «no oficial», sin logos | Revisión de README |

---

## 10. Plan de acción sugerido

**P0 (antes de publicar cualquier código)**

- `LICENSE` MIT y `NOTICE` que separe código (MIT) de datos (CC BY 4.0).
- Toda salida con `attribution` y `data_date`; en las que procedan, fórmula
  literal del SCNE o de `GetCapabilities`.
- Mensaje «no oficial» y ausencia de logotipos del IGN.
- No implementar descarga automática del CdD.
- No cachear ni servir datos catastrales; si se consulta, en vivo y con fecha.
- User-Agent identificable, concurrencia 1, backoff y timeout.

**P1 (primeras versiones)**

- Tabla de endpoints versionada con nodos primario y alternativo.
- Tests de contrato mínimos (capabilities, colecciones, esquema del geocoder,
  atribución).
- `CHANGELOG.md` y política de deprecación.
- Workflow semanal de deriva con `workflow_dispatch` y ejecución en release.
- Reservar `ign-cli` en PyPI/npm.

**P2 (mejoras)**

- Orden `licenses` o `attribution` que consulte el servicio del SCNE
  (`getProductosFecha.php` + `getReconocimiento.php`) y muestre la fórmula.
- Caché local de capabilities y teselas.
- `CITATION.cff`, `SECURITY.md`, plantillas de issue.
- Donaciones opcionales, sin condicionar la licencia ni el acceso a datos.

---

## Anexo A. Registro de verificación

Consultas documentales: 2026-12-15. Sondas HTTP: 2026-12-17. UA
`ign-cli-research/0.1 (probe)`.

| URL | HTTP | Tamaño | Nota |
| --- | --- | --- | --- |
| https://www.ign.es/web/politica-datos | 200 | — | Licencia compatible CC-BY 4.0 |
| https://www.ign.es/web/info-aviso-legal | 200 | — | Aviso legal y RISP |
| https://www.ign.es/resources/licencia/Condiciones_licenciaUso_IGN.pdf | 200 | — | Fórmulas de atribución |
| https://www.boe.es/buscar/act.php?id=BOE-A-2015-14129 | 200 | 63.566 B | Orden FOM/2807/2015 |
| https://centrodedescargas.cnig.es/CentroDescargas/politica-datos | 200 | — | CC BY 4.0; datos de terceros |
| https://centrodedescargas.cnig.es/CentroDescargas/faqs | 200 | — | Preguntas del CdD |
| https://centrodedescargas.cnig.es/CentroDescargas/servicios-web | 200 | — | Catálogo de servicios |
| https://centrodedescargas.cnig.es/CentroDescargas/txtInfoDesc/ManualDescargaAutomatica_ES.pdf | 200 | — | 20 productos; Open Web Start |
| https://centrodedescargas.cnig.es/CentroDescargas/ | 200 | 72.063 B | Home del CdD |
| https://centrodedescargas.cnig.es/CentroDescargas/lidar-tercera-cobertura | 200 | 229.509 B | Ficha con enlaces a licencia y BOE |
| https://centrodedescargas.cnig.es/CentroDescargas/detalleArchivo?sec=12991409 | 200 | 72.343 B | JS con reCAPTCHA v3 y `BOT_DETECTED` |
| https://www.ign.es/web/ide-area-nodo-ide-ign | 200 | — | Directorio de servicios |
| https://www.ign.es/web/preguntas-frecuentes | 200 | 18.266 chars | Sin límites numéricos |
| https://www.ign.es/web/ide-servicios-web | 200 | — | Software: GeoServer, MapServer, GeoWebCache, Deegree |
| https://www.scne.es/productos.html | 302 → 200 | 18.503 B | Selector de reconocimiento; API REST |
| https://www.scne.es/rest.html | 200 | 5.390 B | Documenta el servicio REST |
| https://www.scne.es/api/consultas/schema.json | 200 | 5.304 B | 5 endpoints, sin clave |
| https://www.scne.es/api/consultas/getTiposProducto.php (POST) | 200 | 1.107 B | 19 tipos |
| https://www.scne.es/api/consultas/getProductos.php (POST, typeKey) | 200 | — | Lista de productos |
| https://www.scne.es/api/consultas/getProductosFecha.php (POST) | 200 | — | Devuelve `productKey` numérico |
| https://www.scne.es/api/consultas/getReconocimiento.php (POST, productKey) | 200 | — | Fórmulas literales |
| https://www.ign.es/wms-inspire/ign-base?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0 | 200 | 32.315 B | `Fees` / `AccessConstraints` |
| https://www.ign.es/wms-inspire/ign-base?...GetMap...IGNBaseTodo... | 200 | 76.442 B | PNG 256×256 válido |
| https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetCapabilities&VERSION=1.0.0 | 200 | 116.001 B | `Fees` / `AccessConstraints` |
| https://www.ign.es/wmts/pnoa-ma?...GetTile... | 200 | 16.914 B | JPEG |
| https://www.ign.es/wms-inspire/mdt?SERVICE=WMS&REQUEST=GetCapabilities | **404** | 213 B | Host incorrecto; existe en servicios.idee.es |
| https://www.ign.es/wfs-inspire/redes-geodesicas?SERVICE=WFS&REQUEST=GetCapabilities | **404** | 1.017 B | Prefijo incorrecto; es `/wfs/` |
| https://api-features.ign.es/ | 200 | 3.140 B | JSON |
| https://api-features.ign.es/collections?f=json | 200 | 75.871 B | 11 colecciones |
| https://api-features.ign.es/collections/administrativeboundary/items?limit=1&f=json | 200 | 6.385 B | JSON |
| https://api-features.ign.es/openapi?f=json | 200 | 203.012 B | 62 rutas |
| https://api-coverages.idee.es/collections?f=json | 200 | 138.705 B | JSON |
| https://www.cartociudad.es/geocoder/api/geocoder/candidates?q=Puerta%20del%20Sol | 200 | 8.921 B | JSON |
| https://www.ign.es/atom/ds.es.xml | 200 | 19.662 B | 3 entradas |
| https://www.idee.es/csw-inspire-idee/srv/spa/csw?...ID=spaignPNOA2025 | 200 | 47.539 B | Metadatos con licencia |
| https://www.eea.europa.eu/en/legal-notice | 200 | — | CC-BY de la EEA |
| https://land.copernicus.eu/en/data-policy | 200 | — | Acceso libre y abierto |
| https://www.catastro.hacienda.gob.es/pdf/ovc/licdescargaES.pdf | 200 | — | Licencia de descarga |
| https://www.catastro.hacienda.gob.es/ayuda/condicionesuso.htm | 200 | — | Bloqueo de 10 días |
| https://datos.gob.es/es/catalogo/e0dat0002-api-de-descarga-de-objetos-geograficos-api-features-del-sistema-cartografico-nacional-de-espana | 200 | — | Licencia: CC BY 4.0 |
| https://pypi.org/pypi/ign-cli/json | **404** | — | Nombre libre |
| https://pypi.org/pypi/ign/json | 200 | — | Nombre ocupado |
| https://registry.npmjs.org/ign-cli | **404** | — | Nombre libre |
| https://docs.github.com/en/billing/concepts/product-billing/github-actions | 200 | — | Runners estándar gratis en públicos |
| https://docs.pypi.org/trusted-publishers/ | 200 | — | Publicación OIDC |

Muestras guardadas: `samples/scne_reconocimiento.json` (6.357 B, 8 productos).
Scripts: `probes/20_licencias_probe.sh` y `probes/20_scne_atribucion.py`.

## Anexo B. Cuestiones abiertas y no verificadas

| Cuestión | Estado | Qué hacer |
| --- | --- | --- |
| «Real Decreto 1551/2019» | NO LOCALIZADO | Confirmar la referencia o eliminarla; usar Orden FOM/2807/2015 |
| Límite numérico de peticiones del IGN/CNIG | NO PUBLICADO | Aplicar cortesía propia; preguntar a `consulta@cnig.es` si se prevé uso intensivo |
| Licencia por colección en OGC API Features | No se observó campo `license` por colección | Usar la política general y los metadatos CSW |
| Licencia de las capas catastrales dentro de CartoCiudad | PARTIAL | No redistribuir en bloque; consultar antes de ofrecer capa |
| Bloqueo del CdD desde IP de datacenter | Reportado antes; hoy 200 | Anotar; no eludir; documentar el flujo manual |
| Texto exacto de atribución de ERF/EEA para CLC | PARCIAL | Copiar el de la ficha de la EEA si se usa esa vía |
| Disponibilidad de GitHub Sponsors | No verificado | Comprobar elegibilidad al darse de alta |
| Procedencia npm (provenance) | Recomendación | Verificar en la primera publicación |
| Consulta sobre el nombre «ign-cli» | No realizada | Escribir a `consulta@cnig.es` si se quiere una respuesta oficial |
