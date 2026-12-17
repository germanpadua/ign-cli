#!/usr/bin/env python3
"""Consulta empírica de PyPI (JSON API) y npm (registry search) para ign-cli.

Uso: python3 probes/pypi_npm.py pypi owslib laspy ...  |  python3 probes/pypi_npm.py npm "ign cnig"
"""
import json
import sys
import time
import urllib.parse

import requests

UA = "ign-cli-research/0.1 (probe)"


def pypi(name):
    url = f"https://pypi.org/pypi/{name}/json"
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    if r.status_code != 200:
        print(f"PyPI {name:<20} HTTP {r.status_code}")
        return
    d = r.json()
    info = d["info"]
    rels = d.get("releases", {})
    dates = []
    for v, files in rels.items():
        for f in files:
            if f.get("upload_time_iso_8601"):
                dates.append((f["upload_time_iso_8601"], v))
    last = max(dates) if dates else ("?", "?")
    print(f"PyPI {name:<18} HTTP 200  v{info['version']:<12} lic={(info.get('license') or info.get('license_expression') or '?')[:25]:<25} "
          f"req_py={info.get('requires_python')}  last_upload={last[0][:10]} ({last[1]})  size={r.headers.get('content-length')}b")
    print(f"     summary: {(info.get('summary') or '')[:150]}")
    urls = info.get("project_urls") or {}
    print(f"     urls: {info.get('home_page')} | {list(urls.items())[:3]}")
    print(f"     requires_dist[:12]: {(info.get('requires_dist') or [])[:12]}")


def npm_search(q, size=20):
    url = "https://registry.npmjs.org/-/v1/search?" + urllib.parse.urlencode({"text": q, "size": size})
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    print(f"\nnpm search '{q}' -> HTTP {r.status_code}, total={r.json().get('total')}")
    for o in r.json().get("objects", []):
        p = o["package"]
        print(f"   {p['name']:<40} v{p.get('version'):<12} {p.get('date','')[:10]} | {(p.get('description') or '')[:110]}")


if __name__ == "__main__":
    if sys.argv[1] == "npm":
        for q in sys.argv[2:]:
            npm_search(q)
    else:
        for n in sys.argv[2:]:
            pypi(n)
            time.sleep(0.3)
