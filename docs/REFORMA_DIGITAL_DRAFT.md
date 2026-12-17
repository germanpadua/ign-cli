# Borrador para contribución a Reforma Digital

> Documento de trabajo local. No abrir issues ni PRs hasta confirmar la publicación del repositorio `germanpadua/ign-cli`.

---

## 1. Borrador de issue / discusión en `samuelcorsan/reforma-digital`

**Título:** `feat(clis): propuesta para añadir ign-cli (IGN, CNIG e IDEE)`

**Cuerpo:**

Hola,

Siguiendo las pautas de `clis/README.md`, quería consultar antes de abrir PR si encaja incorporar [`ign-cli`](https://github.com/germanpadua/ign-cli) (v0.1.0) en `clis/ign/`.

### Qué hace
CLI en Python (`>=3.11`, solo `click` + `httpx` + stdlib) de solo lectura y sin cuenta ni claves para consultar los servicios geoespaciales oficiales de España (IGN, CNIG e IDEE):
- `elevation`, `profile`, `transform` (`api-processes.idee.es`)
- `bounds`, `search` (`api-features.ign.es`: límites administrativos y Nomenclátor NGBE)
- `map`, `ortho` (WMS IGN: mapa base y PNOA actual/histórico)
- `dem` (WCS 2.0.1 MDT/MDS)
- `quakes` (GeoRSS sismología IGN)

### Cumplimiento de `clis/README.md`
- **Licencia:** `MIT` (con `NOTICE` separando código MIT y datos CC BY 4.0 `scne.es`, incluyendo `meta.attribution` literal en cada respuesta).
- **Salida y errores:** JSON estable en `stdout` (`{command, ok, results, meta}` y `--format ndjson`) y errores JSON en `stderr` con códigos de salida estables (`0/1/2/3/4/5/6/7/130`).
- **Cuenta / acciones que cambian algo:** ninguna; acceso anónimo y 100% solo lectura. No automatiza descargas del Centro de Descargas protegidas por reCAPTCHA.
- **Pruebas:** 79 tests offline con fixtures reales recortados + 9 tests `live` opt-in (`IGN_CLI_LIVE=1`), `ruff` y `mypy --strict` limpios.

### Puntos a acordar antes de la PR
1. **Carácter de CLI propia:** es un repositorio nuevo propio (`germanpadua/ign-cli`), no de un tercero externo. ¿Os encaja bajo `clis/ign/` como submódulo?
2. **No solape con Catastro ni CartoCiudad (PR #313):** v0.1.0 deja fuera Catastro (ya en `packages/mcp`) y deja fuera la geocodificación de CartoCiudad para no solaparse con la PR #313.
3. **Orden `mcp`:** v0.1.0 es CLI pura (para mantener la primera entrega acotada); si os interesa, la orden `ign mcp` (stdio, solo lectura) está prevista como siguiente paso sobre los mismos adaptadores.

---

## 2. Borrador de `clis/ign/README.md` para la PR en `reforma-digital`

```markdown
# ign-cli

CLI en Python (`>=3.11`) para consultar los servicios geoespaciales oficiales de España (IGN, CNIG e IDEE): elevaciones, perfiles, límites administrativos, topónimos NGBE, mapas base, ortofotos PNOA actuales e históricas, recortes MDT/MDS (WCS) y sismología.

- **Repositorio:** `https://github.com/germanpadua/ign-cli`
- **Licencia:** MIT (datos consultados bajo CC BY 4.0 `scne.es`, con atribución obligatoria en `meta.attribution`)
- **Salida JSON:** sí, por defecto en `stdout` (`--format json|pretty|ndjson`) y errores JSON en `stderr` con códigos de salida estables (`0, 1, 2, 3, 4, 5, 6, 7, 130`).
- **Cuenta:** no requiere cuenta ni claves.
- **Acciones que cambian algo:** ninguna; 100% solo lectura. No automatiza descargas del Centro de Descargas protegidas por reCAPTCHA.
- **MCP:** pendiente para v0.2/v1.0 (`ign mcp` por stdio sobre los mismos adaptadores).
- **Solapes:** no consulta Catastro (cubierto en `packages/mcp`) ni CartoCiudad (en PR #313).

`upstream/` es el repositorio de `ign-cli` fijado en el commit de `v0.1.0`. Al actualizar el submódulo, comprobar que el contrato JSON y los códigos de salida siguen coincidiendo con este README.
```
