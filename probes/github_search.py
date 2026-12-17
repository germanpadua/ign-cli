#!/usr/bin/env python3
"""Búsqueda empírica en GitHub (API REST) para el análisis competitivo de ign-cli.

Uso: python3 probes/github_search.py [--save]
Requiere gh auth (usa token de gh) o variable GITHUB_TOKEN.
Guarda muestras JSON recortadas en samples/ si se pasa --save.
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse

import requests

UA = "ign-cli-research/0.1 (probe)"
API = "https://api.github.com"


def token():
    t = os.environ.get("GITHUB_TOKEN")
    if t:
        return t
    try:
        return subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except Exception:
        return None


def gh(path, params):
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    h = {"Accept": "application/vnd.github+json", "User-Agent": UA,
         "X-GitHub-Api-Version": "2022-11-28"}
    tk = token()
    if tk:
        h["Authorization"] = f"Bearer {tk}"
    r = requests.get(url, headers=h, timeout=30)
    return r.status_code, r.json() if r.headers.get("content-type", "").startswith("application/json") else {}


def search_repos(q, sort="stars", per_page=15):
    return gh("/search/repositories", {"q": q, "sort": sort, "order": "desc", "per_page": per_page})


def repo(owner_name):
    return gh(f"/repos/{owner_name}", {})


if __name__ == "__main__":
    queries = sys.argv[1:]
    out = {}
    for q in queries:
        code, data = search_repos(q)
        items = data.get("items", []) if isinstance(data, dict) else []
        out[q] = {"http": code, "total": data.get("total_count") if isinstance(data, dict) else None,
                  "items": [{"full_name": i["full_name"], "stars": i["stargazers_count"],
                             "pushed_at": i["pushed_at"], "language": i.get("language"),
                             "license": (i.get("license") or {}).get("spdx_id"),
                             "description": (i.get("description") or "")[:160],
                             "html_url": i["html_url"]} for i in items]}
        print(f"\n### {q}  [HTTP {code}, total={out[q]['total']}]")
        for i in out[q]["items"]:
            print(f"  {i['stars']:>6} {i['full_name']:<45} {i['pushed_at'][:10]} {i['license']} | {i['description']}")
        time.sleep(1.2)
    if "--save" in sys.argv:
        pass
