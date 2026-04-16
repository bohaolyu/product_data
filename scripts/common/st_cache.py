"""Sensor Tower request-side caches.

Two on-disk JSON caches under `output/`:

  1. `.st_capabilities.json` — endpoint capability flags (e.g. `active_users`
     returned 403 → don't try again).
  2. `.st_cache/<sha256>.json` — per-(endpoint, params) response cache with a
     date-aware TTL: queries whose `end_date` is within the last 3 days get
     a short TTL (data still revising); older queries get a long TTL.

Both are cheap, file-based, and meant to bound monthly API quota usage. Tests
disable both by passing `cache_dir=None` and `caps_path=None`.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

DEFAULT_CAPS_PATH = Path("output/.st_capabilities.json")
DEFAULT_CACHE_DIR = Path("output/.st_cache")

# TTL knobs (seconds).
TTL_FRESH_DATA = 2 * 3600          # 2h: end_date within last 3 days
TTL_STABLE_DATA = 30 * 24 * 3600   # 30d: end_date older than 3 days
TTL_NO_DATE = 6 * 3600             # 6h: no date params (search etc.)


def _today() -> date:
    return date.today()


def pick_ttl(params: dict) -> int:
    """Date-aware TTL for response cache."""
    end_str = params.get("end_date") or params.get("date")
    if not end_str:
        return TTL_NO_DATE
    try:
        end_d = date.fromisoformat(str(end_str)[:10])
    except ValueError:
        return TTL_NO_DATE
    return TTL_FRESH_DATA if (_today() - end_d).days <= 3 else TTL_STABLE_DATA


# ---------------------------------------------------------------------------
# Capability flags
# ---------------------------------------------------------------------------
class STCapabilities:
    """Persisted endpoint-availability flags. e.g. active_users → False after 403.

    Use `disabled(name)` to early-exit before issuing an HTTP request, and
    `mark_disabled(name)` after observing a 403/401 response.
    """
    def __init__(self, path: Path | None = DEFAULT_CAPS_PATH):
        self.path = Path(path) if path else None
        self._data: dict[str, Any] = {}
        if self.path and self.path.exists():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self._data = {}

    def disabled(self, endpoint: str) -> bool:
        rec = self._data.get(endpoint)
        return bool(rec and rec.get("enabled") is False)

    def mark_disabled(self, endpoint: str, reason: str = "") -> None:
        if not self.path:
            return
        self._data[endpoint] = {
            "enabled": False, "reason": reason,
            "marked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self._save()

    def _save(self) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, ensure_ascii=False, indent=2),
                             encoding="utf-8")


# ---------------------------------------------------------------------------
# Response cache
# ---------------------------------------------------------------------------
def _key(path: str, params: dict) -> str:
    """Stable hash of (path, sorted params), excluding auth_token and `_=...`."""
    clean = {k: v for k, v in params.items() if k not in ("auth_token", "_")}
    payload = json.dumps([path, sorted(clean.items())], ensure_ascii=False,
                         default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


class STResponseCache:
    """Per-(endpoint, params) JSON cache with date-aware TTL.

    Disabled when `cache_dir is None` OR env `ST_NO_CACHE=1` is set.
    """
    def __init__(self, cache_dir: Path | None = DEFAULT_CACHE_DIR):
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if os.environ.get("ST_NO_CACHE"):
            self.cache_dir = None

    @property
    def enabled(self) -> bool:
        return self.cache_dir is not None

    def get(self, path: str, params: dict) -> Optional[Any]:
        if not self.enabled:
            return None
        f = self.cache_dir / f"{_key(path, params)}.json"
        if not f.exists():
            return None
        try:
            entry = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        stored_at = entry.get("stored_at")
        ttl = entry.get("ttl_seconds")
        if not stored_at or ttl is None:
            return None
        try:
            ts = datetime.fromisoformat(stored_at)
        except ValueError:
            return None
        if datetime.now(timezone.utc) - ts > timedelta(seconds=ttl):
            return None
        return entry.get("data")

    def put(self, path: str, params: dict, data: Any) -> None:
        if not self.enabled:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        f = self.cache_dir / f"{_key(path, params)}.json"
        entry = {
            "path": path,
            "params": {k: v for k, v in params.items() if k != "auth_token"},
            "stored_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "ttl_seconds": pick_ttl(params),
            "data": data,
        }
        try:
            f.write_text(json.dumps(entry, ensure_ascii=False, default=str),
                         encoding="utf-8")
        except OSError:
            pass
