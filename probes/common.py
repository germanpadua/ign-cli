"""Shared helpers for ign-cli research probes.

All probes are polite: clear User-Agent, 30 s timeout, small responses only.
Binary responses are NOT stored; only headers + size + magic bytes are recorded.
"""
from __future__ import annotations

import json
import os
import struct
import time
from datetime import datetime, timezone

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
UA = "ign-cli-research/0.1 (probe)"
HEADERS = {"User-Agent": UA, "Accept": "*/*"}
MAX_SAMPLE_BYTES = 45_000  # keep samples < 50 KB

os.makedirs(SAMPLES, exist_ok=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def image_dimensions(content: bytes, content_type: str = "") -> dict:
    """Best-effort width/height for PNG, JPEG and TIFF without external deps."""
    ct = (content_type or "").lower()
    try:
        if content.startswith(b"\x89PNG\r\n\x1a\n") and len(content) >= 24:
            w, h = struct.unpack(">II", content[16:24])
            return {"width": w, "height": h}
        if content[:2] == b"\xff\xd8":
            i = 2
            while i < len(content) - 9:
                if content[i] != 0xFF:
                    i += 1
                    continue
                marker = content[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", content[i + 5 : i + 9])
                    return {"width": w, "height": h}
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg_len = struct.unpack(">H", content[i + 2 : i + 4])[0]
                i += 2 + seg_len
            return {}
        if content[:4] in (b"II*\x00", b"MM\x00*"):
            endian = "<" if content[:2] == b"II" else ">"
            ifd_off = struct.unpack(endian + "I", content[4:8])[0]
            n = struct.unpack(endian + "H", content[ifd_off : ifd_off + 2])[0]
            dims = {}
            for k in range(n):
                off = ifd_off + 2 + k * 12
                tag, typ, count, val = struct.unpack(endian + "HHI4s", content[off : off + 12])
                if tag in (256, 257) and typ == 3:
                    dims["width" if tag == 256 else "height"] = struct.unpack(endian + "H", val[:2])[0]
                elif tag in (256, 257) and typ == 4:
                    dims["width" if tag == 256 else "height"] = struct.unpack(endian + "I", val)[0]
            if "width" in dims and "height" in dims:
                return dims
    except Exception:
        pass
    return {}


def _is_text(resp: requests.Response) -> bool:
    ctype = (resp.headers.get("Content-Type") or "").lower()
    if any(k in ctype for k in ("json", "xml", "text", "html", "javascript", "csv", "plain", "gml")):
        return True
    if any(k in ctype for k in ("image", "octet-stream", "zip", "pdf", "tiff", "png", "jpeg", "gif")):
        return False
    try:
        resp.content[:64].decode("utf-8")
        return True
    except Exception:
        return False


def fetch(
    name: str,
    url: str,
    params=None,
    method: str = "GET",
    timeout: int = 30,
    save: bool = True,
    snippet: int = 400,
    json_body=None,
    data=None,
    headers=None,
    extra_meta: dict | None = None,
) -> dict:
    """Perform one request, time it, and save a small evidence sample."""
    h = dict(HEADERS)
    if headers:
        h.update(headers)
    if json_body is not None and "Content-Type" not in h:
        h["Content-Type"] = "application/json"
    t0 = time.time()
    result = {
        "name": name,
        "date": now_iso(),
        "method": method,
        "url": url,
        "params": params or {},
        "requested_url": requests.Request(method, url, params=params).prepare().url,
    }
    if json_body is not None:
        result["json_body"] = json_body
    try:
        resp = requests.request(
            method,
            url,
            params=params,
            json=json_body,
            data=data,
            headers=h,
            timeout=timeout,
            allow_redirects=True,
        )
        elapsed_ms = round((time.time() - t0) * 1000, 1)
        size = len(resp.content)
        result.update(
            {
                "http": resp.status_code,
                "elapsed_ms": elapsed_ms,
                "bytes": size,
                "content_type": resp.headers.get("Content-Type"),
                "final_url": resp.url,
                "ok": 200 <= resp.status_code < 300,
            }
        )
        ctype = (resp.headers.get("Content-Type") or "").lower()
        text_like = _is_text(resp)
        meta = {
            "name": name,
            "date": now_iso(),
            "url": result["requested_url"],
            "method": method,
            "http": resp.status_code,
            "elapsed_ms": elapsed_ms,
            "bytes": size,
            "content_type": ctype,
            "final_url": resp.url,
        }
        if data:
            meta["form_keys"] = sorted(data.keys())
        if json_body is not None:
            meta["json_body"] = json_body
        if extra_meta:
            meta.update(extra_meta)
        if text_like:
            text = resp.text
            meta["text_head"] = text[:800]
            if save:
                path = os.path.join(SAMPLES, name if os.path.splitext(name)[1] else name + ".txt")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text[:MAX_SAMPLE_BYTES])
                meta["sample_file"] = os.path.basename(path)
                meta["sample_truncated"] = len(text) > MAX_SAMPLE_BYTES
                meta["total_chars"] = len(text)
            result["text_snippet"] = text[:snippet]
            if len(text) <= 30_000:
                try:
                    result["json_data"] = json.loads(text)
                except Exception:
                    pass
        else:
            magic = resp.content[:16].hex()
            meta["magic_hex"] = magic
            meta["is_binary"] = True
            dims = image_dimensions(resp.content, ctype)
            if dims:
                meta.update(dims)
            if save:
                path = os.path.join(SAMPLES, name + ".meta.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False, indent=2)
                meta["sample_file"] = os.path.basename(path)
            result["text_snippet"] = f"<binary {size} bytes, magic={magic}>"
            result["body_preview"] = resp.content[:300].decode("utf-8", "replace")
        if save and text_like:
            with open(os.path.join(SAMPLES, name + ".meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        result["meta"] = meta
    except Exception as e:  # noqa: BLE001
        result.update(
            {
                "http": None,
                "elapsed_ms": round((time.time() - t0) * 1000, 1),
                "error": f"{type(e).__name__}: {e}",
                "ok": False,
            }
        )
    time.sleep(0.8)  # courtesy delay between requests
    return result


def save_json(name: str, obj) -> str:
    path = os.path.join(SAMPLES, name if name.endswith(".json") else name + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    size = os.path.getsize(path)
    if size >= 50_000:
        raise ValueError(f"{path} is {size} bytes (>=50KB); trim the sample")
    return path


def compact(r: dict, keep_meta: bool = False) -> dict:
    out = {
        k: v
        for k, v in r.items()
        if k in ("name", "date", "method", "url", "params", "json_body", "requested_url", "http",
                 "elapsed_ms", "bytes", "content_type", "final_url", "ok", "error")
    }
    if r.get("text_snippet"):
        out["snippet"] = r["text_snippet"][:400]
    if keep_meta and r.get("meta"):
        out["meta"] = {k: v for k, v in r["meta"].items() if k != "text_head"}
    return out


def print_result(r: dict) -> None:
    out = {"name": r.get("name"), "http": r.get("http"), "ms": r.get("elapsed_ms"), "bytes": r.get("bytes")}
    if r.get("error"):
        out["error"] = r["error"]
    if r.get("text_snippet"):
        out["snippet"] = r["text_snippet"][:280].replace("\n", " ")
    print(json.dumps(out, ensure_ascii=False))
