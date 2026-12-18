# AGENTS.md — Convenciones de `ign-cli`

## Qué es este repositorio
CLI agent-first en Python `>=3.11` (licencia MIT) para consultar servicios geoespaciales oficiales de España (IGN, CNIG, IDEE). Sin cuenta, sin claves, sin LLMs internos y de solo lectura.

> Nota: los documentos y muestras originales de investigación (`REPORT.md`, `API_INVENTORY.md`, `VERIFICATION.md`, `CLI_SPEC.md`, `probes/`, `samples/`, `docs/`, `data/`) conviven en este repo y **no deben modificarse ni borrarse**.

## Reglas técnicas
- **Dependencias del núcleo:** únicamente `click>=8.1`, `httpx>=0.27` y biblioteca estándar. Prohibido añadir `geopandas`, `rasterio`, `gdal`, `pdal`, `owslib`, `typer`, `pydantic` o `rich` al núcleo.
- **Cabecera SPDX:** todo fichero `.py` en `src/` y `tests/` debe comenzar con `# SPDX-License-Identifier: MIT`.
- **Contrato de salida:**
  - `stdout`: un único JSON `{command, ok, results, meta}` (o líneas NDJSON en `--format ndjson`).
  - `stderr`: errores siempre en JSON `{"error":{"code","message",...}}` con código de salida estable (`0/1/2/3/4/5/6/7/130`).
  - `meta.attribution`: obligatorio y no vacío en toda respuesta de datos (CC BY 4.0 `scne.es`).
- **Opciones globales:** usar `@common_options` en cada subcomando para aceptar flags globales antes y después del subcomando.
- **Anti-bot / CNIG:** no automatizar descargas del Centro de Descargas protegidas por reCAPTCHA.

## Verificación local
```bash
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/mypy src
```

Los tests `live` contra servicios reales están desactivados por defecto y solo deben ejecutarse bajo demanda:
```bash
IGN_CLI_LIVE=1 .venv/bin/pytest -m live -q
```

## Autonomía y aprobaciones
- **Ejecutar sin preguntar:** editar código, tests y documentación no protegida; ejecutar `pytest` (offline y `live` si forma parte del objetivo), `ruff`, `mypy`, builds locales (`wheel`/`sdist`), pruebas en entornos temporales, corregir fallos evidentes y hacer `git commit` en local.
- **Pedir aprobación solo para:** `git push`, crear o mover etiquetas/releases públicas, publicar en PyPI, abrir issues o PRs en repositorios externos, modificar/borrar archivos protegidos o acciones destructivas/irreversibles (salvo que el usuario ya lo haya autorizado explícitamente en el turno actual).
