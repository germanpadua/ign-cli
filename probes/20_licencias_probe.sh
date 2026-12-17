#!/usr/bin/env bash
# Sonda de licencias y terminos de servicio de IGN/CNIG (2026-12-17).
# Solo lecturas pequenas y secuenciales. Guarda cabeceras y tamanos.
# Uso: bash probes/20_licencias_probe.sh [directorio_salida]
set -uo pipefail
OUT="${1:-/tmp/ign_licencias_probe}"
UA="ign-cli-research/0.1 (probe)"
mkdir -p "$OUT"

urls=(
  "https://www.ign.es/web/politica-datos"
  "https://www.ign.es/web/info-aviso-legal"
  "https://www.ign.es/resources/licencia/Condiciones_licenciaUso_IGN.pdf"
  "https://www.boe.es/buscar/act.php?id=BOE-A-2015-14129"
  "https://centrodedescargas.cnig.es/CentroDescargas/politica-datos"
  "https://www.scne.es/api/consultas/schema.json"
  "https://www.ign.es/wms-inspire/ign-base?SERVICE=WMS&REQUEST=GetCapabilities&VERSION=1.3.0"
  "https://www.ign.es/wmts/pnoa-ma?SERVICE=WMTS&REQUEST=GetCapabilities&VERSION=1.0.0"
  "https://api-features.ign.es/collections?f=json"
  "https://api-coverages.idee.es/collections?f=json"
  "https://www.cartociudad.es/geocoder/api/geocoder/candidates?q=Puerta%20del%20Sol"
  "https://www.ign.es/atom/ds.es.xml"
)

for u in "${urls[@]}"; do
  name=$(printf '%s' "$u" | md5sum | cut -c1-8)
  printf '=== %s\n' "$u"
  curl -sS -m 30 -A "$UA" -D "$OUT/$name.headers" -o "$OUT/$name.body" \
    -w 'HTTP %{http_code} | %{size_download} B | %{content_type} | %{time_total}s\n' "$u" || true
  sleep 0.6
done

echo "--- terminos en capabilities (WMS ign-base / WMTS pnoa-ma)"
for f in "$OUT"/*.body; do
  if grep -qi "ows:Fees\|<Fees>" "$f" 2>/dev/null; then
    echo "[$f]"
    grep -oiE "<(ows:)?(Fees|AccessConstraints)[^>]*>[^<]*" "$f" | head -4
  fi
done
