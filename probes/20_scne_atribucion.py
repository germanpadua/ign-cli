#!/usr/bin/env python3
"""Consulta las formulas de atribucion del Sistema Cartografico Nacional.

Servicio publico del SCNE (sin clave), documentado en
https://www.scne.es/rest.html y https://www.scne.es/api/consultas/schema.json

Los endpoints son POST con formulario. getProductosFecha.php devuelve el
productKey NUMERICO que getReconocimiento.php espera; pasar el identificador
textual devuelve HTTP 500. Por eso se resuelve primero.

Uso:
    python3 probes/20_scne_atribucion.py
    python3 probes/20_scne_atribucion.py --solo 167 168 33
"""
import argparse
import json
import time
import urllib.parse
import urllib.request

API = "https://www.scne.es/api/consultas/"
UA = "ign-cli-research/0.1 (probe)"

# identificador, descripcion (la pareja que usa el selector del SCNE)
PRODUCTOS = [
    ("LiDAR-PNOA-cob3", "LIDAR - 3ª Cobertura (2022-2025)"),
    ("MDT25-cob2", "MDT25 - 2ª Cobertura"),
    ("MDT05-cob1", "MDT05 - 1ª Cobertura"),
    ("MDS05", "Modelo Digital de Superficies MDS05 - 1ª Cobertura"),
    ("SIOSE", "SIOSE"),
    ("CLC", "CORINE-Land Cover"),
    ("PNOA", "Ortofotos PNOA anuales"),
    ("CartoCiudad", "CartoCiudad"),
]


def post(endpoint: str, data: dict) -> str:
    req = urllib.request.Request(
        API + endpoint,
        data=urllib.parse.urlencode(data).encode(),
        headers={
            "User-Agent": UA,
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", nargs="*", help="productKey numericos a consultar")
    ap.add_argument("--salida", default="samples/scne_reconocimiento.json")
    args = ap.parse_args()

    salida = {}
    if args.solo:
        for key in args.solo:
            salida[key] = json.loads(post("getReconocimiento.php", {"productKey": key}))
            print("==", key)
            for row in salida[key]:
                print("  ", row.get("level"), row.get("description"))
            time.sleep(0.8)
    else:
        for ident, desc in PRODUCTOS:
            try:
                fechas = json.loads(
                    post("getProductosFecha.php", {"identifier": ident, "description": desc})
                )
                if not fechas:
                    print("SIN FECHAS:", ident)
                    continue
                key = fechas[0]["productKey"]
                salida[ident] = json.loads(
                    post("getReconocimiento.php", {"productKey": key})
                )
                print("==", ident, key, "-", len(salida[ident]), "formulas")
            except Exception as exc:  # noqa: BLE001
                print("ERROR", ident, exc)
            time.sleep(0.8)

    with open(args.salida, "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, indent=1)
    print("escrito", args.salida)


if __name__ == "__main__":
    main()
