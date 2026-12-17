"""Utilidades comunes para las sondas empíricas de ign-cli-research.

Fecha de trabajo: 2026-12-15. User-Agent cortés y único.
Uso: from api_00_common import probe, probe_many
"""
import json
import os
import time
import urllib.request
import urllib.error

UA = "ign-cli-research/0.1 (probe; ficha investigacion 2026-12-15)"
TIMEOUT = 30
SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")
os.makedirs(SAMPLES, exist_ok=True)


def probe(url, want_body=False, max_body=48000, accept=None, method="GET"):
    """GET (o HEAD) una URL. Devuelve dict con status, size, ctype, ms, error, body(trunc)."""
    t0 = time.time()
    req = urllib.request.Request(url, method=method)
    req.add_header("User-Agent", UA)
    req.add_header("Accept", accept or "*/*")
    out = {"url": url, "method": method}
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(max_body + 1)
            out["status"] = r.status
            out["ctype"] = r.headers.get("Content-Type")
            cl = r.headers.get("Content-Length")
            out["clen_header"] = int(cl) if (cl and cl.isdigit()) else None
            out["size"] = len(data)
            out["truncated"] = len(data) > max_body
            if want_body:
                out["body"] = data[:max_body].decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        out["status"] = e.code
        out["error"] = e.reason
        out["ctype"] = e.headers.get("Content-Type") if e.headers else None
        try:
            b = e.read(4000)
            out["size"] = len(b)
            if want_body:
                out["body"] = b.decode("utf-8", "replace")
        except Exception:
            out["size"] = None
    except Exception as e:
        out["status"] = None
        out["error"] = f"{type(e).__name__}: {e}"
    out["ms"] = int((time.time() - t0) * 1000)
    return out


def probe_many(urls, delay=0.6, **kw):
    res = []
    for u in urls:
        res.append(probe(u, **kw))
        time.sleep(delay)
    return res


def show(res, maxlen=400):
    for r in res:
        body = (r.get("body") or "").replace("\n", " ")[:maxlen]
        print(f"{r.get('status')} | {r.get('size')}B | {r.get('ctype')} | {r['url']}")
        if body:
            print("   ", body)
        if r.get("error"):
            print("    ERR:", r["error"])


def save_json(name, obj):
    p = os.path.join(SAMPLES, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p
