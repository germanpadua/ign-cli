# Contribuir a `ign-cli`

Gracias por tu interés en contribuir a `ign-cli`. Este proyecto sigue las convenciones técnicas recogidas en [`AGENTS.md`](AGENTS.md).

## Entorno de desarrollo

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Antes de abrir una PR, asegúrate de que pasan todos los controles locales sin red:

```bash
.venv/bin/pytest -q
.venv/bin/ruff check src tests
.venv/bin/mypy src
```

## Reglas técnicas obligatorias

- **Python `>= 3.11`** y cabecera `# SPDX-License-Identifier: MIT` en todo fichero `.py` dentro de `src/` y `tests/`.
- **Dependencias del núcleo:** únicamente `click>=8.1`, `httpx>=0.27` y biblioteca estándar. No añadas `geopandas`, `rasterio`, `gdal`, `pdal`, `owslib`, `typer`, `pydantic`, `rich` ni `Pillow` al núcleo.
- **Contrato de salida:**
  - `stdout`: JSON único `{command, ok, results, meta}` (o líneas NDJSON con `"attribution"` en `--format ndjson`).
  - `stderr`: errores siempre en JSON `{"error":{"code","message",...}}` con código de salida estable (`0/1/2/3/4/5/6/7/130`).
  - `meta.attribution`: obligatorio y no vacío en toda respuesta de datos (CC BY 4.0 `scne.es`).
- **Opciones globales:** todo subcomando debe usar `@common_options` para aceptar flags globales antes y después del subcomando.
- **Sin automatización anti-bot:** nunca automatices descargas del Centro de Descargas del CNIG protegidas por reCAPTCHA.
- **Material de investigación intacto:** no modifiques ni borres `REPORT.md`, `API_INVENTORY.md`, `VERIFICATION.md`, `CLI_SPEC.md`, `probes/`, `samples/`, `docs/`, `data/`.

## Añadir o modificar un adaptador y sus pruebas

1. Encapsula la lógica del servicio en `src/ign_cli/adapters/<servicio>.py` y valida semánticamente la respuesta (errores HTTP 200, cabeceras de imagen/XML, tipos de datos, invalidación de caché ante `SchemaChangedError`).
2. Expón el comando en `src/ign_cli/commands/<cmd>.py` usando `@common_options`, `--dry-run`, `--provenance` y `retrieved_at=resp.retrieved_at`.
3. Añade fixtures reales recortados (`< 50 KB`, fechados) en `tests/fixtures/` y pruebas offline con `httpx.MockTransport` + `CliRunner` cubriendo casos positivos, errores y bordes.
4. Los tests `live` (`@pytest.mark.live` en `tests/live/`) deben seguir siendo opt-in (`IGN_CLI_LIVE=1`) y nunca ejecutarse en la CI de PR.

## Compatibilidad

- Sigue SemVer (`CHANGELOG.md`): en `0.y.z` evita romper el envoltorio JSON, los códigos de salida o los nombres de comandos sin documentarlo en `CHANGELOG.md`.
