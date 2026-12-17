# SPDX-License-Identifier: MIT
"""Unit tests for atomic XDG DiskCache."""

from __future__ import annotations

from pathlib import Path

from ign_cli.cache import DiskCache


def test_cache_key_deterministic() -> None:
    k1 = DiskCache.make_key("get", "https://example.org", params={"b": 2, "a": 1})
    k2 = DiskCache.make_key("GET", "https://example.org", params={"a": 1, "b": 2})
    k3 = DiskCache.make_key("GET", "https://example.org", params={"a": 1, "b": 3})
    assert k1 == k2
    assert k1 != k3


def test_cache_hit_miss_and_ttl_expiration(tmp_path: Path) -> None:
    now = [1000.0]
    cache = DiskCache(tmp_path, clock=lambda: now[0])
    key = cache.make_key("POST", "https://api-processes.idee.es/processes/getElevation/execution")

    assert cache.get(key) is None
    cache.set(key, b'{"values":[17.26]}', ttl_s=60, content_type="application/json")

    hit = cache.get(key)
    assert hit is not None
    assert hit.data == b'{"values":[17.26]}'
    assert hit.content_type == "application/json"

    now[0] = 1059.9
    assert cache.get(key) is not None

    now[0] = 1060.0
    assert cache.get(key) is None


def test_cache_disabled_and_corrupt_meta(tmp_path: Path) -> None:
    disabled = DiskCache(tmp_path, enabled=False)
    key = disabled.make_key("GET", "https://example.org")
    disabled.set(key, b"abc", ttl_s=60)
    assert disabled.get(key) is None

    cache = DiskCache(tmp_path)
    cache.set(key, b"abc", ttl_s=0)
    assert cache.get(key) is None

    cache.set(key, b"abc", ttl_s=60)
    (tmp_path / f"{key}.meta.json").write_text("{corrupt", encoding="utf-8")
    assert cache.get(key) is None


def test_cache_set_degrades_gracefully_on_os_error(tmp_path: Path) -> None:
    not_a_dir = tmp_path / "file_blocking_dir"
    not_a_dir.write_text("x", encoding="utf-8")
    cache = DiskCache(not_a_dir / "nested")
    key = cache.make_key("GET", "https://example.org")
    cache.set(key, b"payload", ttl_s=60)
    assert cache.get(key) is None
