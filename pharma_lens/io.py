from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


UNKNOWN_VALUES = {"", "na", "n/a", "none", "null", "unknown", "not found", "not_found"}


def normalize_scalar(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.lower() in UNKNOWN_VALUES:
            return None
        return stripped
    return value


def normalize_bool(value: Any) -> bool | None:
    value = normalize_scalar(value)
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    lowered = str(value).strip().lower()
    if lowered in {"yes", "y", "true", "t", "1"}:
        return True
    if lowered in {"no", "n", "false", "f", "0"}:
        return False
    return None


def read_records(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [{key: normalize_scalar(value) for key, value in row.items()} for row in csv.DictReader(handle)]
    if suffix == ".json":
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            data = data.get("records", data.get("candidates", data.get("acquisitions", [])))
        if not isinstance(data, list):
            raise ValueError("JSON input must be a list or an object with records/candidates/acquisitions")
        return [{key: normalize_scalar(value) for key, value in row.items()} for row in data]
    raise ValueError(f"Unsupported input format: {path.suffix}. Use CSV or JSON.")
