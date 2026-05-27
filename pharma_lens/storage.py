from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


STORE_DIRS = (
    "acquirers",
    "acquisitions",
    "signals",
    "hypotheses",
    "watchlist",
    "validation",
    "inputs",
)


def ensure_store(root: Path) -> None:
    for name in STORE_DIRS:
        (root / name).mkdir(parents=True, exist_ok=True)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: Any, *, overwrite: bool = True) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite immutable file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", value.strip()).strip("_")
    return cleaned or "unknown"


def next_sequence_id(existing: list[str], prefix: str, width: int = 3) -> str:
    max_seen = 0
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$")
    for item in existing:
        match = pattern.match(item)
        if match:
            max_seen = max(max_seen, int(match.group(1)))
    return f"{prefix}-{max_seen + 1:0{width}d}"
