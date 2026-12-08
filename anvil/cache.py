"""Incremental build cache for Anvil."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, Iterable


def _file_sig(path: Path) -> str:
    st = path.stat()
    return f"{st.st_mtime_ns}:{st.st_size}"


def compute_signature(files: Iterable[Path], extra: str = "") -> str:
    h = hashlib.sha256()
    if extra:
        h.update(extra.encode("utf-8"))
    for p in sorted(files, key=lambda x: str(x)):
        if p.is_file():
            h.update(str(p).encode("utf-8"))
            h.update(_file_sig(p).encode("utf-8"))
    return h.hexdigest()


class BuildCache:
    def __init__(self, cache_file: Path) -> None:
        self.cache_file = cache_file
        self.data: Dict[str, str] = {}
        if cache_file.is_file():
            try:
                self.data = json.loads(cache_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.data = {}

    def is_dirty(self, key: str, sig: str, outputs: Iterable[Path] = ()) -> bool:
        if self.data.get(key) != sig:
            return True
        return any(not out.exists() for out in outputs)

    def mark_clean(self, key: str, sig: str) -> None:
        self.data[key] = sig

    def save(self) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.cache_file.write_text(
            json.dumps(self.data, indent=2) + "\n", encoding="utf-8"
        )
