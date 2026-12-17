#!/usr/bin/env bash
# Pruebas iniciales del orquestador (2026-12-17). Reproducible, cortés.
UA="ign-cli-research/0.1 (probe)"
set -x

# 1. Puntos de entrada: estado y tamaño
curl -sS -m 20 -A "$UA" -o /dev/null -w "%{http_code} %{size_download}B %{time_total}s\n" https://api-features.ign.es/
curl -sS -m 20 -A "$UA" -o /dev/null -w "%{http_code} %{size_download}B %{time_total}s\n" https://api-processes.idee.es/
curl -sS -m 20 -A "$UA" -o /dev/null -w "%{http_code} %{size_download}B %{time_total}s\n" https://api-maps.ign.es/
curl -sS -m 20 -A "$UA" -o /dev/null -w "%{http_code} %{size_download}B %{time_total}s\n" https://centrodedescargas.cnig.es/CentroDescargas/

# 2. Colecciones y procesos
curl -sS -m 20 -A "$UA" "https://api-features.ign.es/collections?f=json" -o /tmp/af.json
curl -sS -m 20 -A "$UA" "https://api-processes.idee.es/processes" -o /tmp/ap.json

# 3. Elevación (WKT; geojson falla con "Error updating job")
curl -sS -m 30 -A "$UA" -X POST "https://api-processes.idee.es/processes/getElevation/execution" \
  -H "Content-Type: application/json" \
  -d '{"inputs":{"geom":"POINT(-2.46 36.84)","formato":"wkt"}}'

# 4. Búsqueda por nombre: namedplace con filtro por propiedad (q= no filtra)
curl -sS -m 20 -A "$UA" --get --data-urlencode "etiqueta=Sierra Nevada" --data-urlencode "limit=3" --data-urlencode "f=json" \
  "https://api-features.ign.es/collections/namedplace/items"

# 5. Mapa WMS (Madrid, 400x400)
curl -sS -m 30 -A "$UA" -o /tmp/wms.png -w "%{http_code} %{size_download}B %{content_type} %{time_total}s\n" \
  "https://www.ign.es/wms-inspire/ign-base?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=IGNBaseTodo&STYLES=&FORMAT=image/png&CRS=EPSG:4326&BBOX=40.40,-3.72,40.43,-3.68&WIDTH=400&HEIGHT=400"
