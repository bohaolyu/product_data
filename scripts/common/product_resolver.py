"""Product ID cache on disk. One JSON file keyed by user-input product name."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Optional


class ProductCache:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._data: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self._data = {}

    def get(self, name: str) -> Optional[dict[str, Any]]:
        return self._data.get(name)

    def set(self, name: str, entry: dict[str, Any]) -> None:
        entry = dict(entry)
        entry.setdefault("verified_at", date.today().isoformat())
        self._data[name] = entry

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
