#!/usr/bin/env python3
"""Ficha de repositorios concretos vía API de GitHub (metadatos + README).

Uso: python3 probes/repo_details.py owner/repo [...]
"""
import base64
import json
import os
import subprocess
import sys

import requests

UA = "ign-cli-research/0.1 (probe)"
API = "https://api.github.com"


def token():
    try:
        return subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except Exception:
        return os.environ.get("GITHUB_TOKEN")


def h():
    d = {"Accept": "application/vnd.github+json", "User-Agent": UA}
    t = token()
    if t:
        d["Authorization"] = f"Bearer {t}"
    return d


for full in sys.argv[1:]:
    r = requests.get(f"{API}/repos/{full}", headers=h(), timeout=30)
    if r.status_code != 200:
        print(f"\n## {full}: HTTP {r.status_code}")
        continue
    d = r.json()
    print(f"\n## {d['full_name']}  (HTTP {r.status_code})")
    print(f"   {d['html_url']}")
    print(f"   stars={d['stargazers_count']} forks={d['forks_count']} issues={d['open_issues_count']} lang={d.get('language')} "
          f"license={(d.get('license') or {}).get('spdx_id')} created={d['created_at'][:10]} pushed={d['pushed_at'][:10]} "
          f"archived={d['archived']}")
    print(f"   desc: {d.get('description')}")
    print(f"   topics: {d.get('topics')}")
    rd = requests.get(f"{API}/repos/{full}/readme", headers=h(), timeout=30)
    if rd.status_code == 200:
        txt = base64.b64decode(rd.json()["content"]).decode("utf-8", "replace")
        print(f"   readme_size={len(txt)} chars")
        print("   --- README head ---")
        for line in txt.splitlines()[:45]:
            print("   | " + line[:170])
