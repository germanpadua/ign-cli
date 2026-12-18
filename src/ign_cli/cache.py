# SPDX-License-Identifier: MIT
"""Atomic XDG disk cache with per-service TTLs."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TTL_ELEVATION = 30 * 86400
TTL_FEATURES = 30 * 86400
TTL_CAPABILITIES = 86400
TTL_QUAKES = 300


@dataclass(frozen=True)
class CacheEntry:
    """Cached payload and metadata."""

    data: bytes
    content_type: str
    created_at: float
    expires_at: float


class DiskCache:
    """Simple atomic file-per-key disk cache."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        enabled: bool = True,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.cache_dir = cache_dir
        self.enabled = enabled
        self._clock = clock if clock is not None else time.time

    @staticmethod
    def make_key(
        method: str,
        url: str,
        params: Mapping[str, Any] | None = None,
        json_body: Any = None,
    ) -> str:
        """Compute deterministic SHA-256 cache key."""
        normalized_params = sorted(
            (str(k), "" if v is None else str(v)) for k, v in (params or {}).items()
        )
        payload = {
            "method": method.upper(),
            "url": url,
            "params": normalized_params,
            "json": json_body,
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _paths(self, key: str) -> tuple[Path, Path]:
        return self.cache_dir / f"{key}.bin", self.cache_dir / f"{key}.meta.json"

    def get(self, key: str) -> CacheEntry | None:
        """Return a valid, unexpired cache entry or None."""
        if not self.enabled:
            return None
        bin_path, meta_path = self._paths(key)
        if not (bin_path.exists() and meta_path.exists()):
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            expires_at = float(meta["expires_at"])
            created_at = float(meta["created_at"])
            content_type = str(meta.get("content_type", ""))
            if self._clock() >= expires_at:
                return None
            data = bin_path.read_bytes()
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return CacheEntry(
            data=data,
            content_type=content_type,
            created_at=created_at,
            expires_at=expires_at,
        )

    def set(
        self,
        key: str,
        data: bytes,
        ttl_s: int,
        *,
        content_type: str = "",
    ) -> None:
        """Store data atomically if caching is enabled and ttl_s > 0."""
        if not self.enabled or ttl_s <= 0:
            return
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            now = self._clock()
            meta = {
                "content_type": content_type,
                "created_at": now,
                "expires_at": now + ttl_s,
            }
            meta_bytes = json.dumps(meta, separators=(",", ":")).encode("utf-8")
            bin_path, meta_path = self._paths(key)
            self._write_atomic(bin_path, data)
            self._write_atomic(meta_path, meta_bytes)
        except OSError:
            return

    def delete(self, key: str) -> None:
        """Remove a cached entry and its metadata if present."""
        if not self.enabled:
            return
        bin_path, meta_path = self._paths(key)
        for target in (bin_path, meta_path):
            with contextlib.suppress(OSError):
                target.unlink(missing_ok=True)

    def _write_atomic(self, target: Path, content: bytes) -> None:
        fd, tmp_name = tempfile.mkstemp(prefix=".cache-", dir=str(self.cache_dir))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                handle.flush()
            os.replace(tmp_path, target)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
