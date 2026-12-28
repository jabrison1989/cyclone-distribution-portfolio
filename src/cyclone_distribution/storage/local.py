"""Local filesystem package storage boundary."""

from __future__ import annotations

import os
from pathlib import Path

from cyclone_distribution.models.release import validate_storage_key


class LocalPackageStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def ensure_available(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)
        if not self._root.is_dir() or not os.access(self._root, os.R_OK | os.W_OK | os.X_OK):
            raise OSError("package storage is unavailable")

    def resolve(self, storage_key: str) -> Path:
        key = validate_storage_key(storage_key)
        resolved = (self._root / key).resolve()
        if resolved != self._root and self._root not in resolved.parents:
            raise ValueError("storage key escapes package root")
        return resolved

    def is_readable(self, storage_key: str) -> bool:
        path = self.resolve(storage_key)
        return path.is_file() and os.access(path, os.R_OK)
