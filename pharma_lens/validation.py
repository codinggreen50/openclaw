from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from .storage import read_json, write_json

VALID_OUTCOMES = {"acquired", "not_acquired", "invalidated", "pending"}


def _find_hypothesis(root: Path, hypothesis_id: str) -> Path:
    matches = sorted((root / "hypotheses").glob(f"{hypothesis_id}_*.json"))
    if not matches:
        raise FileNotFoundError(f"No immutable hypothesis file found for {hypothesis_id}")
    return matches[0]


def _load_outcomes(root: Path) -> dict[str, Any]:
    return read_json(
        root / "validation" / "outcomes.json",
        default={"version": 1, "outcomes": []},
    ) or {"version": 1, "outcomes": []}


def _performance_summary(outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    final_outcomes = [item for item in outcomes if item.get("outcome") in {"acquired", "not_acquired", "invalidated"}]
    counts = Counter(item.get("outcome") for item in outcomes)
    resolved_counts = Counter(item.get("outcome") for item in final_outcomes)
    correct = sum(1 for item in final_outcomes if item.get("outcome") == "acquired")
    total_resolved = len(final_outcomes)
    return {
        "version": 1,
        "total_outcomes_recorded": len(outcomes),
        "total_resolved_outcomes": total_resolved,
        "outcome_counts": dict(sorted(counts.items())),
        "resolved_outcome_counts": dict(sorted(resolved_counts.items())),
        "hit_rate": round(correct / total_resolved, 4) if total_resolved else None,
        "notes": [
            "Performance is based on manually recorded local outcomes only.",
            "Immutable hypothesis files are not mutated by validation.",
        ],
    }


def record_outcome(
    root: Path,
    *,
    hypothesis_id: str,
    outcome: str,
    outcome_date: date,
    notes: str | None = None,
) -> dict[str, Any]:
    if outcome not in VALID_OUTCOMES:
        raise ValueError(f"Unsupported outcome: {outcome}. Expected one of: {', '.join(sorted(VALID_OUTCOMES))}")

    hypothesis_path = _find_hypothesis(root, hypothesis_id)
    hypothesis_payload = read_json(hypothesis_path)
    outcomes_payload = _load_outcomes(root)
    outcomes = outcomes_payload.setdefault("outcomes", [])

    record = {
        "hypothesis_id": hypothesis_id,
        "hypothesis_file": str(hypothesis_path.relative_to(root)),
        "subject": hypothesis_payload.get("subject"),
        "outcome": outcome,
        "outcome_date": outcome_date.isoformat(),
        "recorded_date": date.today().isoformat(),
        "notes": notes,
    }
    outcomes.append(record)

    write_json(root / "validation" / "outcomes.json", outcomes_payload)
    performance = _performance_summary(outcomes)
    write_json(root / "validation" / "model_performance.json", performance)
    return record
