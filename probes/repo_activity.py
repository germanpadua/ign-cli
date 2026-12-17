#!/usr/bin/env python3
"""Actividad de repositorios: últimos commits, commits en 90 días, releases, issues abiertos.

Uso: python3 probes/repo_activity.py owner/repo [...]
"""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import requests

UA = "ign-cli-research/0.1 (probe)"


def h():
    d = {"Accept": "application/vnd.github+json", "User-Agent": UA}
    try:
        t = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    except Exception:
        t = os.environ.get("GITHUB_TOKEN")
    if t:
        d["Authorization"] = f"Bearer {t}"
    return d


since = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()

for full in sys.argv[1:]:
    c = requests.get(f"https://api.github.com/repos/{full}/commits", headers=h(),
                     params={"per_page": 5}, timeout=30)
    last = c.json()[0]["commit"]["committer"]["date"][:10] if c.status_code == 200 and c.json() else "?"
    c2 = requests.get(f"https://api.github.com/repos/{full}/commits", headers=h(),
                      params={"since": since, "per_page": 100}, timeout=30)
    n90 = len(c2.json()) if c2.status_code == 200 else -1
    rel = requests.get(f"https://api.github.com/repos/{full}/releases", headers=h(),
                       params={"per_page": 2}, timeout=30)
    rtxt = "none"
    if rel.status_code == 200 and rel.json():
        r0 = rel.json()[0]
        rtxt = f"{r0.get('tag_name')} @ {r0.get('published_at','')[:10]}"
    print(f"{full:<45} last_commit={last} commits_90d={n90} latest_release={rtxt} http={c.status_code}")
