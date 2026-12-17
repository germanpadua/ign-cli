# ign-cli — investigación y proyecto

Investigación de viabilidad de `ign-cli` (CLI de IGN/CNIG/IDEE para agentes de IA, contribución a
Reforma Digital). Ejecutada el 2026-12-17 con peticiones reales, revisión del repo de Reforma Digital
(clon `f815adf`), de GitHub/PyPI/npm y de las licencias oficiales.

**Conclusión: CONDITIONAL GO.** Lee [`REPORT.md`](REPORT.md) (empieza por «Respuesta corta»).

| Fichero | Qué es |
|---|---|
| `REPORT.md` | Informe principal: respuestas directas, matriz de priorización 1-10, recomendación |
| `REFORMA_DIGITAL.md` | Anatomía del monorepo, catálogo de CLIs, MCP, convenciones y proceso |
| `API_INVENTORY.md` | 80 servicios (64 VERIFIED) con endpoint, protocolo, formato, límites y licencia |
| `api_inventory.json` | Inventario estructurado de los 80 servicios |
| `VERIFICATION.md` | Los 13 casos mínimos: URL, HTTP, tiempo, tamaño, formato y veredicto |
| `COMPETITIVE_ANALYSIS.md` | Qué existe, solapes, análisis crítico de 11 librerías, riesgos |
| `LICENCIAS.md` | CC BY 4.0, fórmulas literales de atribución, Catastro, costes y sostenibilidad |
| `CLI_SPEC.md` | Comandos, argumentos, salidas, errores, códigos de salida, caché |
| `ARCHITECTURE.md` | Python + click + httpx, estructura, adaptadores, tests, CI, MCP |
| `ROADMAP.md` | v0.1, v0.2, v1.0: funcionalidades, esfuerzo, riesgos, criterios de aceptación |
| `IMPLEMENTATION_PROMPT.md` | Prompt autocontenido (con endpoints verificados) para implementar el MVP |
| `probes/` | 42 scripts reproducibles (Python/shell) |
| `samples/` | Muestras pequeñas de respuestas reales y metadatos de las binarias |
| `docs/CONTEXTO.md`, `docs/NOTAS_ORQUESTADOR.md` | Contexto de trabajo y pruebas iniciales |

Reproducir la primera pasada:

```bash
cd ign-cli
bash probes/00_orquestador_pruebas_iniciales.sh
```

Aviso: los datos del IGN/CNIG son **CC BY 4.0**; si reutilizas sus resultados, cita la atribución literal
que figura en `LICENCIAS.md` §2.2.
