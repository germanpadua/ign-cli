# Reforma Digital: arquitectura, CLIs y encaje de `ign-cli`

Informe empírico · 2026-12-17 · clon local de `reforma-digital` en `f815adf` (2026-12-15, depth 1), API de GitHub (`gh`, autenticado) y web `reforma-digital.es` (2026-12-17). Todas las cifras de pruebas y ficheros son conteos estáticos sobre el clon; los clones de los upstream se hicieron aparte en un directorio temporal local y pueden ir por delante del commit fijado (solo `vinted-cli` difería: `a878920` frente al fijado `3558e5b`).

## 1. Anatomía del monorepo

| Capa | Contenido (2026-12-17) |
| --- | --- |
| Raíz | pnpm `11.1.1`, Node `>=22.18` (`.nvmrc`: `24`), ESM, MIT. 759 ficheros versionados, ~63.600 líneas TS/TSX, 52 ficheros de prueba. |
| `apps/` (4) | `web` (Next.js 16.3.8, Next runtime `nodejs` en MCP), `extension` (Chrome MV3), `playground`, `ingestion` (Python `>=3.12`, ruff/pytest, datos del Congreso). |
| `packages/` (14) | `bridge`, `react`, `registry`, `runtime`, `design`, `core`, `db`, `ai`, `evals`, `retrieval`, `government`, `alsa`, `renfe`, `mcp`. |
| `sites/` (4) | `dni`, `extranjeria`, `hacienda`, `registro-asociaciones`; uno por portal, con `site.config.json`, `pages/`, `fixtures/`, `tests/`. |
| `clis/` (6) | `alsa`, `digimobil`, `renfe`, `vinted`, `vodafone`, `wallapop`: `upstream/` (submódulo git) + `README.md`. **No está en `pnpm-workspace.yaml`** (`apps/*`, `packages/*`, `sites/*`). |
| `scripts/`, `tests/` | `build.mjs`, `package.mjs`, `site-*.mjs`, `check-workspaces.mjs`, `audit-bundle.mjs`; tests de web/búsqueda/MCP en `tests/*.test.ts` y e2e en `tests/e2e/`. |
| Tooling | TypeScript `7.0.2`, turbo `2.5.8`, vitest `5.0.0`, oxlint `1.86.0` (+ `oxlint-tsgolint`, anti-slop de Ultracite), prettier `3.9.6`, knip `6.45.1`, Playwright `1.63.0`. Catálogo pnpm con versiones compartidas (`@modelcontextprotocol/server` `2.4.0`, `zod` `4.6.5`, React 19.2.8) y `minimumReleaseAge: 10080` (7 días). |
| Gates | `pnpm check` = `lint && check:workspaces && knip && typecheck && test && build && audit:bundle` (`package.json`). `lint` es `oxlint --deny-warnings --report-unused-disable-directives-severity=error .`; 10 reglas básicas + 2 anti-slop (`CONTRIBUTING.md:83`). |
| Tests | `vitest.config.ts`: proyecto `extension` (jsdom; `packages/**/*.test.ts`, `sites/**/*.test.ts`) y `search` (node; `tests/*.test.ts`). Playwright con `pnpm test:e2e` (laboratorio local). |
| CI | `.github/workflows/ci.yml`: jobs `js` (`format:check`, `check`, `package`), `e2e`, `python` (ruff 0.17.5 + pytest de `apps/ingestion`), `workflows` (zizmor); el único check requerido es `check` (agregador `alls-green`). `quality.yml` (live-regression) solo con `LIVE_EVALS_ENABLED=true` y sin `pull_request_target`. |
| Exclusión de `clis/` | `oxlint.config.ts` `ignorePatterns: ['clis/*/upstream/**']`; `.prettierignore` `clis/*/upstream/`; `knip.json` excluye `clis/*/upstream/**`. «Nada se compila ni se prueba todavía desde `upstream/`» (`clis/README.md:13-15`). |
| Docs | `README.md`, `CONTRIBUTING.md` (portales y extensión), `DESIGN.md` (UI; §8.10 biblioteca MCP, líneas 269-277), `docs/ARCHITECTURE.md` (extensión: paquetes, runtime, build, pruebas), `SECURITY.md`, `AGENTS.md`. |

## 2. Catálogo de las CLIs existentes

Pin = commit del gitlink en `HEAD` (`git ls-tree HEAD clis/<n>/upstream`). Estrellas y lenguaje: API de GitHub, 2026-12-17.

| CLI | Autor / repo | Lenguaje | Qué hace | Cuenta / escritura | `mcp` | Pin |
| --- | --- | --- | --- | --- | --- | --- |
| `alsa-cli` | ahorrandocon20/alsa-cli (MIT, 4★) | Python ≥3.12 | Paradas, horarios, precios y seguimiento «Localiza tu bus» | Sin cuenta; ninguna orden paga ni reserva | No; servidor aparte `alsa-mcp` (extra `mcp`, 3 herramientas) | `eb83d64` |
| `digimobil-cli` | saam-rk/digi-mobil-cli (MIT, 0★) | Python ≥3.10 | Mi DIGI: datos, saldo, facturas, líneas, fibra | Cuenta; solo lectura | No | `794ed43` |
| `renfe-cli` | luisgonzaleznf/renfe-cli (MIT, 123★) | Python ≥3.12 | Estaciones, horarios, precios, retrasos en directo | Sin cuenta; `open`/`checkout` abren/compra en Chrome | No | `fbfbbe2` |
| `vinted-cli` | Microck/vinted-cli (MIT, 8★) | Go 1.25 | Búsqueda, avisos, chat, ofertas, propios artículos | Cuenta para favoritos/chat/gestión | Sí: `vinted mcp` (14 herramientas de lectura) + `mcp install` | `3558e5b` |
| `vodafone-cli` | luisgonzaleznf/vodafone-cli (MIT, 6★) | Python ≥3.12 | Mi Vodafone: líneas, consumo, facturas, revisiones | Cuenta (usuario+contraseña+SMS); `invoices claim` presenta una revisión | No | `bdfb354` |
| `wallapop-cli` | Microck/wallapop-cli (MIT, 49★) | Go | Búsqueda, avisos, chat, gestión de anuncios | Cuenta para chat/favoritos/anuncios | Sí: `wallapop mcp` (4 herramientas; chat desactivado con `chatToolsEnabled`) | `a84a9e6` |

Documentación: un `README.md` por CLI (18-37 líneas), mismo esquema: qué hace y licencia, JSON, cuenta/almacén de sesión, órdenes que cambian algo, MCP, nota sobre `upstream/` y, cuando aplica, solape con `packages/` y qué revisar al mover el submódulo. Ejemplos destacados:

- `clis/alsa/README.md`: `alsa-mcp` no es orden `mcp`; la TUI abre un Chrome con CDP en `~/.cache/alsa-cli/chrome` que «hay que cerrarlo después de pagar»; solape con `packages/alsa` (port de *queguagua*, no de alsa-cli).
- `clis/vinted/README.md`: «Al revisarla, comprueba que `listTools()` y `withheld` en `internal/mcp/tools.go` siguen coincidiendo con lo que dice este README».
- `clis/digimobil/README.md`: sesión de 15 minutos, caducada termina con `auth_expired` (código 3); probado solo en Windows 11 con Chrome.

## 3. Arquitectura MCP

- **Librería `packages/mcp`** (`@reforma-digital/mcp`, exporta `.` y `./comun`): una fábrica `create<Fuente>Mcp()` por fuente en `src/<fuente>.ts`; 18 servidores exportados en `src/index.ts` (BOE, INE, Eustat, Catastro, Municipios, Carburantes, Red Eléctrica, Contratación, Subvenciones, Tráfico, Idescat, BORME, Presupuestos, SERPAVI, CNMV, Eurostat, BCE, Banco de España) y 7 herramientas del Congreso en el mismo `index.ts`. 15 ficheros `*.test.ts` y 147 llamadas `it(...)` estáticas.
- **Base común (`src/comun.ts`)**: `server(info, instructions, register)` crea `McpServer` (`version: '0.1.0'`, `responseMode: 'json'`); `run(source, produce)` devuelve `content` con JSON `pretty` + texto de fuente y, en error, solo mensajes de `SourceError` («otro podría llevar URLs o datos internos»); `get()` con `AbortSignal.timeout(20_000)`; `READ_ONLY_EXTERNAL` (`readOnlyHint`, `destructiveHint: false`, `idempotentHint`, `openWorldHint`).
- **Servidores fuera de la librería**: `packages/renfe` (port a TypeScript de renfe-cli, commit `ac226de`; 4 herramientas `find_stations`, `search_trains`, `train_status`, `list_delays`), `packages/alsa` (port de *queguagua*, commit `eb37f7c`; 2 herramientas `find_stops`, `search_buses`), Congreso en `apps/web/lib/congreso/mcp.ts`. Total: **21 servidores** y ~74 herramientas.
- **Registro**: `apps/web/lib/mcp/servidores.ts` construye un `Record<id, handler>` con los 21 `create…Mcp()`/`congresoMcp()` y lo envuelve con `contarUso(id, …)` (PostHog: servidor, herramienta, error, duración; **nunca argumentos**, `uso.ts`). No hay registro declarativo aparte: añadir un servidor = exportar en `packages/mcp/src/index.ts`, importar y añadir al mapa de `servidores.ts`.
- **Catálogo**: `apps/web/lib/mcp/catalog.ts` guarda solo metadatos (id, nombre, categoría, ámbito, resumen, logo, escena, ejemplos); las herramientas se piden al propio servidor con `tools/list` (DESIGN.md:272); categorías/ámbitos en `categorias.ts`.
- **Rutas**: `apps/web/app/mcp/[id]/route.ts` acepta POST (handler MCP manual, `runtime = 'nodejs'`); GET de navegador redirige 303 a la ficha y el resto recibe 405. `apps/web/app/mcp/[id]/[tool]/route.ts` expone cada herramienta por GET en texto plano «para Instinct». Guías Markdown generadas desde los mismos datos en `/developers/mcp.md` y `/developers/mcp/<id>.md` (`app/developers/md/[...path]/route.ts`, `lib/developers/markdown.ts`).
- **Despliegue**: dentro de la web; `packages/renfe/README.md` y `packages/alsa/README.md` piden revisar en Vercel región europea y regla de cortafuegos que deje pasar `/mcp/<id>` sin desafío anti-bots. Sin sesiones ni claves; solo lectura de datos públicos.

Verificado en la web (UA `ign-cli-research/0.1 (probe)`): `GET /developers/mcp` 200, 159.641 B; `GET /developers/mcp.md` 200, 21.294 B, lista 21 servidores; `GET /developers/mcp/catastro.md` 200, 5.562 B; `POST /mcp/catastro` `tools/list` 200, 3.712 B (SSE), devuelve `ver_inmueble`, `buscar_direccion`, `buscar_coordenadas`.

## 4. Requisitos y convenciones para añadir una CLI

Según `clis/README.md` («Añadir una CLI», líneas 30-50): acordarlo antes con el autor y los mantenedores y comprobar licencia `LICENSE` compatible con MIT, JSON en cada orden y errores con código de salida estable, cuenta (si necesita sesión y dónde la guarda), acciones que cambian algo (pagar, reservar, enviar, presentar), MCP (orden `mcp`) y solapes con un servidor de la misma fuente en `packages/`. Después: `git submodule add -b main <repo> clis/<nombre>/upstream`, fijar commit con `git -C … checkout <commit>`, `git add`; rama desde `main`; si `.gitmodules` choca, actualizar con `main` y conservar ambos bloques. Dependabot revisa submódulos cada semana (`.github/dependabot.yml`, prefijo `chore(clis)`).

Convenciones de contribución (`AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`):

- Rama `<usuario>/feature-name`; título de commit/PR `type(scope): resultado`, tipos `feat|fix|docs|refactor|test|perf|chore`; título y descripción en castellano preservando identificadores (`AGENTS.md:51-54`). Una PR = un objetivo, <~1.500 líneas a mano; plantilla `.github/pull_request_template.md` con secciones `Change`, `Verification`, `Impact`, `Agent assistance` (cabeceras en inglés, texto en castellano).
- Antes de pedir revisión: revisión independiente de correctitud en contexto limpio y con otro modelo (`/code-review` o `/review`), arreglar o rebatir cada hallazgo, y luego Ponytail Review (simplicidad). No hay revisión automática en PRs (`CONTRIBUTING.md:105`). Ojo: `CONTRIBUTING.md` escribe `npm run …` aunque el gestor real es `pnpm`.
- `pnpm check` en verde, comentarios resueltos y aprobación de CODEOWNERS si se toca una ruta protegida (`CONTRIBUTING.md:99-103`).
- Reglas de datos publicados (`AGENTS.md:69-71`): prohibido convertir un fallo o falta de fuente en un dato plausible (lista vacía, cero, caché caducada sin decirlo); error explícito o estado vacío que diga que no está disponible. Relevante para un MCP de IGN.
- `CONTRIBUTING.md` **no cubre CLIs ni MCP** (solo portales), `docs/ARCHITECTURE.md` tampoco menciona MCP: la convención real de un servidor MCP se deduce de las PR #260 y #313: `packages/mcp/src/<id>.ts` + `<id>.test.ts`, export en `index.ts`, alta en `servidores.ts`, metadatos en `catalog.ts` (y `categorias.ts` si es nueva), escena PNG en `apps/web/lib/mcp/escenas/` desde `apps/web/escenas-mcp/template.html`, logo en `apps/web/public/…`, casos en `tests/mcp-preguntar.test.ts`, y prueba de la fuente real en la descripción de la PR.

## 5. Tres CLIs de referencia técnica

Elegidas por ser las más maduras y por cubrir los dos patrones de integración que necesita `ign-cli`: CLI propia sin MCP (`renfe-cli`, ya portada a TypeScript), CLI con servidor MCP separado (`alsa-cli`) y CLI con orden `mcp` (vía preferida, `vinted-cli`).

| Aspecto | `renfe-cli` | `alsa-cli` | `vinted-cli` |
| --- | --- | --- | --- |
| Lenguaje / repo | Python ≥3.12; `src/renfe/`, `tests/`, `pyproject.toml` (uv_build) | Python ≥3.12; `src/alsa/` + `src/alsa/tui/`; hatchling | Go 1.25; `cmd/vinted`, `internal/{cli,mcp,output,config,galleton}`, `docs-site/` |
| CLI | Typer; comandos `stations`, `search`, `delays`, `status`, `watch`, `open` (`cli.py:135-447`) | Typer; `bus`, `track`, `stations`; TUI Textual; `alsa` y `alsa-mcp` como scripts | Cobra; subcomandos `search`, `item`, `user`, `chat`, `offer`, `watch`, `auth`, `mcp`, `mcp install` |
| Pruebas | 11 ficheros `tests/test_*.py`, 331 `def test_`; HTTP simulado; marcador `live` solo con `RENFE_LIVE=1`; CI Linux/macOS × Python 3.12/3.13 + arranque Windows | 6 ficheros, 92 `def test_`, 2.302 líneas (incluye `test_mcp.py`, `test_tracking.py`); offline | 49 ficheros `*_test.go`, 336 `func Test`; `make check` = vet, staticcheck, tests, gofmt; CI exige `docs-check` |
| Distribución | `uv tool install git+…`; **no está en PyPI** (el nombre está cogido) | `uv tool install git+…` y con extra `"alsa-cli[mcp] @ git+…"`; no está en PyPI | Releases GoReleaser (linux/darwin/windows amd64/arm64), `curl install.sh`, Homebrew tap, Scoop, npm, `go install`; `checksums.txt` con attestation |
| MCP | No tiene; port TypeScript en `packages/renfe` con 4 herramientas | `alsa-mcp` (entry point propio, `fastmcp>=3.2` opcional); 3 herramientas con el mismo JSON que la CLI; arranque `{"command":"alsa-mcp"}` | `vinted mcp` por stdio, 14 herramientas de lectura; `mcp install claude-code|codex|cursor` escribe JSON/TOML (`internal/mcp/install.go`); lista `withheld` de 12 órdenes que no expone (`tools.go:46-60`) |
| Salida JSON | **JSON-first**: stdout un documento JSON (JSON Lines en `watch`); `render` con `allow_nan=False` (`output.py`); errores `{"error":{...}}` por stderr | Texto por defecto; JSON con `--format json` (o `--json`); errores `{"error":{"message":"…"}}` por stderr, código 1 | JSON por defecto (`--format json|jsonl|pretty|toon`); errores por stderr; `--error-format text|json` |
| Códigos de salida | `errors.py`: 0 ok, 1 interno, 2 uso, 3 auth anónima, 5 bloqueo/upstream, 7 API cambió; documentados en README | 0/1; el detalle va en el mensaje JSON (estación desconocida, fecha, bloqueo, timeout) | `internal/output/output.go` y `docs-site/…/exit-codes.mdx`: 0, 1 genérico, 2 uso, 3 auth, 4 no encontrado, 5 bloqueado/cooldown, 6 red, 7 API cambió, 130 interrumpido |
| Documentación / agentes | README extenso con JSON real, códigos de salida, cuándo no reintentar y `## Contributing`; `AGENTS.md` no existe; datos de Renfe fuera de MIT | README con instalación, tabla de comandos, JSON de ejemplo, sección MCP y límites anti-bot; `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` | README + `docs/cli-spec.md` + `AGENTS.md` + sitio Next (`vinted.micr.dev/docs`); referencia de comandos generada desde Cobra |
| Por qué sirve de referencia | Precedente exacto de «CLI Python → port TS → MCP en `packages/`»; contrato de errores y salida muy explícito | Precedente de MCP en proceso separado y de documentar con honestidad el anti-bot y el solape con `packages/` | Precedente de la orden `mcp` preferida, con herramientas de escritura excluidas y distribución multiplataforma |

Evidencia en el repo de Reforma: `clis/renfe/{README.md,upstream}` (20 líneas de README; pin `fbfbbe2`), `packages/renfe/{README.md,src/index.ts,src/tools.ts}` (cita el commit `ac226de` que porta), `clis/alsa/{README.md,upstream}` (32 líneas; pin `eb83d64`), `clis/vinted/{README.md,upstream}` (37 líneas; pin `3558e5b`, revisar `listTools()`/`withheld`), `clis/wallapop/README.md` (misma familia Go de Microck, 4 herramientas y `chatToolsEnabled`).

## 6. Qué hay de IGN / CNIG / Catastro / CartoCiudad

| Pieza | Estado 2026-12-17 | Evidencia |
| --- | --- | --- |
| CLI de IGN o CNIG en `clis/` | **UNAVAILABLE**: ninguna; 6 CLIs y 0 menciones a IGN/CNIG/PNOA/IDEE en `clis/` | `.gitmodules`, `clis/*/README.md`; búsqueda GitHub `cnig` → 1 resultado (PR #313), `pnoa` → 0, `idee` → 0, `instituto geográfico` → 0 |
| MCP de Catastro | **VERIFIED**: existe en producción y en `main` | `packages/mcp/src/catastro.ts` (+ `.test.ts`), exportado en `src/index.ts`, registrado en `servidores.ts` y `catalog.ts` (id `catastro`, categoría `vivienda`); PR #260 de AdriaMarques, fusionada 2026-11-23; `POST /mcp/catastro` `tools/list` 200 con 3 herramientas |
| MCP de CartoCiudad (IGN/CNIG) | **PARTIAL**: PR abierta, no fusionada ni publicada | PR #313 «feat(mcp): añade el servidor MCP de CartoCiudad (geocodificación del IGN)», AzuelZero, 2026-12-07, 9 ficheros, +453; CI `js`, `e2e`, `python`, `workflows` en verde; `mergeable: BEHIND`, sin revisiones; `GET /developers/mcp/cartociudad` → 404 (56.993 B) y no aparece en `/developers/mcp.md` |
| Geometrías del IGN | **VERIFIED** solo como dato de origen, sin cliente de sus servicios | `apps/ingestion/escano/geo.py:3`: «Sale del TopoJSON de `es-atlas` (IGN, con códigos INE)»; `apps/web/lib/spain-regions.provenance.json`: atribución «Instituto Geográfico Nacional; geoBoundaries», CC BY 4.0; `apps/web/components/elecciones/municipalities.tsx:115`: «Fuente: Ministerio del Interior; geometrías del IGN.» |
| Servicios IGN/CNIG desde este servidor | **PARTIAL**: el geocodificador de CartoCiudad responde; el CNIG devuelve 301 en la raíz | 2026-12-17: `GET https://www.cartociudad.es/geocoder/api/geocoder/find?q=Puerta%20del%20Sol,%20Madrid` → 200, 1.938 B, `application/json`, 0,17 s; `GET https://www.ign.es/` → 200, 455 B; `GET https://centrodedescargas.cnig.es/` → 301, 170 B |

Detalle de las dos piezas MCP:

- **Catastro (no es IGN)**: `packages/mcp/src/catastro.ts` consulta los servicios web «de consulta de datos no protegidos» de la Sede Electrónica del Catastro (`https://ovc.catastro.meh.es/OVCServWeb/OVCWcfCallejero`), sin clave. Herramientas `ver_inmueble` (`Consulta_DNPRC`), `buscar_direccion` (`Consulta_DNPLOC`), `buscar_coordenadas` (`Consulta_RCCOOR_Distancia`); paginan, validan letras de control de la referencia de 20 caracteres y remiten a los catastros forales (Araba/Álava, Bizkaia, Gipuzkoa, Navarra). No da titulares ni valor catastral. Es el único solape real de datos con un futuro `ign-cli`.
- **CartoCiudad (IGN/CNIG, en PR)**: `packages/mcp/src/cartociudad.ts` (en la rama de la PR) usa `https://www.cartociudad.es/geocoder/api/geocoder`, con `geocodificar_direccion` (`find?q=`) y `geocodificar_inverso` (`reverseGeocode?lat=&lon=`); zod (dirección 3-300, lat/lon válidos), `redirect: 'error'`, timeout 20 s, caché en memoria de 10 min por URL (máx. 500, no guarda fallos), 204 → error «sin coincidencia», 429 explícito, y devuelve callejero/portal con `referencia_catastral` si es portal. La PR dice 6 pruebas sin red y consultas reales 200/204; la fuente se cita como IGN y CNIG. **Riesgo de duplicidad**: si `ign-cli` incluye geocodificación, debe coordinarse con esta PR o absorberla.

## 7. Proceso de contribución (evidencia) y preguntas antes de `ign-cli`

**Cómo se ha movido el repo en diciembre**: #325 (luisgonzaleznf, 2026-12-13) creó `clis/` con renfe-cli y `clis/README.md`; le siguieron #328 vodafone, #329 alsa, #332 vinted+wallapop y #335 digimobil (2026-12-15), todas con el mismo patrón de 3 ficheros (`.gitmodules`, `clis/<n>/README.md`, `clis/<n>/upstream`). #329 y #335 fueron aprobadas por `luisgonzaleznf`; #330 es el primer bump semanal de Dependabot. Al 2026-12-17 hay **7 PRs de CLI abiertas** (#334 aeat-cli, #337 indexa-cli, #338 CINES, #339 farmacias-cli, #340 wodbuster-cli, #341 dgt-cli+naturgy-cli, #342 emt-madrid-cli) y ~20 PRs MCP abiertas, y 90 issues abiertas en total: la revisión de mantenedores es el cuello de botella.

**Preguntas que haría antes de escribir `ign-cli`** (el autor es el propio contribuyente; no hay repo upstream que acordar):

1. **Precedente**: todas las CLIs de `clis/` son submódulos de terceros; ¿aceptan una CLI propia (sin upstream) o prefieren que viva como `packages/ign` + servidor MCP en la web y que la CLI se publique aparte?
2. **Alcance y fuentes**: ¿qué servicios del IGN/CNIG entran primero (CartoCiudad, callejero, elevaciones/PNOA, API Features, API Processes, descargas del CNIG) y con qué endpoints oficiales, límites de uso y condiciones de acceso automatizado?
3. **Solape**: Catastro ya ocupa `/mcp/catastro`; CartoCiudad está en la PR #313. ¿Se abandona la PR #313 en favor de `ign-cli` + port, se coordina con AzuelZero, o `ign-cli` se limita a lo que no cubre (features, elevaciones, descargas, procesos)?
4. **Dónde se ejecuta**: si no pide cuenta, `clis/README.md` permite servidor en la web; la vía preferida es `ign mcp` local. ¿Quieren las dos (CLI local + `/mcp/ign` en TypeScript) o solo una?
5. **Contrato de interfaz**: nombre y orden `mcp` (`ign mcp` por stdio), herramientas en castellano o inglés, JSON por defecto o `--format json` (alsa no es JSON-first, renfe sí), códigos de salida (¿0/2/3/5/7 como renfe y vinted?), paginación, caché y timeout.
6. **Privacidad**: direcciones y coordenadas pueden ser datos personales y viajan en la URL del GET; ¿se cierra `/mcp/ign/<tool>` por GET, se añade `Cache-Control: no-store`, y la telemetría sigue sin argumentos (como `uso.ts`)? Nada de titulares ni datos protegidos.
7. **Anti-bot y cortesía**: política ante 403/429 y bloqueos por IP (el CNIG ya bloqueó en trabajos previos desde este servidor); sin eludir controles, con User-Agent identificable, esperas y `Retry-After`.
8. **Datos y licencias**: atribución obligatoria en cada respuesta (como `SOURCE` en `packages/mcp`), licencia de cada capa (IGN/CNIG suele ser CC BY 4.0, pero hay capas con condiciones propias), y qué se puede cachear.
9. **Calidad y entrega**: pruebas sin red con recortes reales, prueba marcada `live` opcional, CI sin red; ¿Python (uv, `uv tool install git+…`) o Go (binario + GoReleaser)?; ¿dos PRs (CLI primero, servidor MCP después) para caber en ~1.500 líneas?
10. **Gobernanza**: autoría del repo (cuenta personal), rama `<usuario>/…`, aprobación de CODEOWNERS si se toca `catalog.ts`/`servidores.ts`/CI, y si aceptan actualizar `docs/ARCHITECTURE.md` o `clis/README.md` para documentar MCP (hoy no está documentado).

**Recomendación corta**: `ign-cli` encaja si se plantea como CLI MIT, sin cuenta, JSON-first, con `ign mcp` de solo lectura (o `ign-mcp` si se sigue a alsa), códigos de salida estables, fuentes y atribución en cada respuesta, y un port TypeScript en `packages/ign` si se quiere publicar en `/mcp/ign`. Antes de implementar, cerrar con los mantenedores el solape con la PR #313 (CartoCiudad) y el carácter de primera CLI sin upstream. El MCP de Catastro existente cubre inmuebles/parcelas, no sustituye la geocodificación ni la cartografía del IGN.

## Anexo: fuentes y reproducción

- Repo: `git -C <clon-reforma-digital> log -1` → `f815adfdc0aca62dd657ff198e51c442de4385e1`; `gh api repos/samuelcorsan/reforma-digital` (2026-12-17: 152★, 41 forks, 90 issues abiertas, MIT).
- GitHub: `gh api -X GET search/issues -f q="repo:samuelcorsan/reforma-digital <término>"` para `cnig`, `cartociudad`, `catastro`, `ign `, `instituto geográfico`, `geocod`, `pnoa`, `idee`, `geoportal`; `gh pr view 313/260/329/335/325`; `gh pr list --search "clis in:title"`.
- Web: `curl -A 'ign-cli-research/0.1 (probe)' --max-time 25` a `https://reforma-digital.es/developers/mcp`, `/developers/mcp.md`, `/developers/mcp/catastro.md`, `/developers/mcp/cartociudad`, `POST /mcp/catastro` (`tools/list`), `https://www.cartociudad.es/geocoder/api/geocoder/find?q=Puerta%20del%20Sol,%20Madrid`, `https://www.ign.es/`, `https://centrodedescargas.cnig.es/`.
- Upstream: clones `--depth 1` de `{alsa-cli,digi-mobil-cli,renfe-cli,vinted-cli,vodafone-cli,wallapop-cli}`; metadatos y README vía API de GitHub.
