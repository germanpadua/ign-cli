# Seguridad y privacidad en `ign-cli`

## Alcance

`ign-cli` es una herramienta CLI de **solo lectura** que consulta servicios geoespaciales públicos del IGN, CNIG e IDEE sin cuentas, sin credenciales, sin API keys y sin telemetría propia.

## Privacidad y datos en tránsito

- Los parámetros que introduces en la línea de comandos (coordenadas, bounding boxes, topónimos) se envían directamente por HTTPS a los endpoints oficiales del IGN / CNIG / IDEE (`api-processes.idee.es`, `api-features.ign.es`, `www.ign.es`, `servicios.idee.es`, `wcs-mds.idee.es`).
- No introduzcas datos personales o ubicaciones sensibles si no deseas que lleguen a esos servicios públicos.

## Ficheros locales y caché

- **Caché:** se almacena localmente en `$IGN_CLI_CACHE_DIR`, `$XDG_CACHE_HOME/ign-cli` o `~/.cache/ign-cli` (solo respuestas de texto/JSON/XML válidas). Puedes desactivarla con `--no-cache` (`IGN_CLI_NO_CACHE=1`) o eliminar el directorio en cualquier momento.
- **Escrituras con `--out`:** solo los comandos con `--out` (`bounds`, `map`, `ortho`, `dem`) escriben en disco, validando primero la integridad de la respuesta y usando escritura atómica sin sobrescribir ficheros existentes salvo `--force`.
- **Redirecciones y paginación:** el cliente HTTP bloquea redirecciones hacia `http://` o dominios externos no oficiales, y valida el origen HTTPS de los enlaces de paginación.

## Notificación de vulnerabilidades

- **No publiques detalles de vulnerabilidades, credenciales ni rutas privadas en incidencias públicas.**
- Cuando el repositorio público esté habilitado en GitHub, utiliza el canal privado de reporte (*GitHub Security Advisories* / *Private vulnerability reporting* si está activado en el repositorio) para notificar cualquier problema de seguridad antes de su divulgación pública.
