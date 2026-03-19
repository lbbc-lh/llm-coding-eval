from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class FileCache:
    def __init__(self, cache_dir: str | Path) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _path_for_key(self, key: dict[str, Any]) -> Path:
        digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def get(self, key: dict[str, Any]) -> Any | None:
        path = self._path_for_key(key)
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def set(self, key: dict[str, Any], value: Any) -> None:
        self._path_for_key(key).write_text(json.dumps(value, sort_keys=True))
