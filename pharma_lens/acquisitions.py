from __future__ import annotations

from pathlib import Path
from typing import Any

from .io import read_records
from .storage import read_json, slugify, write_json


ACQUISITION_FIELDS = (
    "target_name",
    "announcement_date",
    "close_date",
    "deal_value",
    "deal_structure",
    "public_private_status",
    "stated_rationale",
    "therapeutic_area",
    "lead_asset",
    "mechanism_of_action",
    "indication",
    "development_stage",
    "revenue_at_acquisition",
    "country",
    "prior_investors_partners",
    "pre_deal_observable_signals",
    "ticker",
    "market_cap_at_announcement",
    "total_pipeline_programs",
    "platform_technology",
    "record_type",
    "source_quality",
    "close_date_confidence",
    "announcement_source_url",
    "completion_source_url",
    "source_url",
    "source_notes",
)


def _value(row: dict[str, Any], field: str) -> Any:
    aliases = {
        "target_name": ("target", "company", "company_name"),
        "public_private_status": ("public_private", "status", "public_status"),
        "prior_investors_partners": ("prior_partners", "prior_investors", "partners"),
        "pre_deal_observable_signals": ("pre_deal_signals", "observable_signals"),
    }
    for key in (field, *aliases.get(field, ())):
        if key in row:
            return row[key]
    return None


def build_acquisition_record(row: dict[str, Any], acquirer: str, index: int) -> dict[str, Any]:
    target = _value(row, "target_name") or "not_found"
    record_id = row.get("id") or row.get("acquisition_id") or f"{index:03d}"
    record = {
        "id": str(record_id),
        "acquirer": acquirer,
        "source": "structured_input",
    }
    for field in ACQUISITION_FIELDS:
        record[field] = _value(row, field)
    record["target_name"] = target
    return record


def acquisition_path(root: Path, acquirer: str, record: dict[str, Any]) -> Path:
    return root / "acquisitions" / f"{acquirer}_{record['id']}_{slugify(record['target_name'])}.json"


def ingest_acquisitions(root: Path, input_path: Path, acquirer: str = "NVS") -> list[Path]:
    rows = read_records(input_path)
    written: list[Path] = []
    acquisition_refs: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        record = build_acquisition_record(row, acquirer, index)
        path = acquisition_path(root, acquirer, record)
        write_json(path, record)
        written.append(path)
        acquisition_refs.append(
            {
                "id": record["id"],
                "target_name": record["target_name"],
                "announcement_date": record.get("announcement_date"),
                "file": str(path.relative_to(root)),
            }
        )

    profile_path = root / "acquirers" / f"{acquirer}.json"
    profile = read_json(profile_path, default={}) or {}
    profile.update(
        {
            "ticker": acquirer,
            "name": profile.get("name") or ("Novartis" if acquirer == "NVS" else acquirer),
            "scope": "MVP offline acquirer profile",
            "acquisition_count": len(acquisition_refs),
            "acquisitions": acquisition_refs,
            "todos": [
                "Add year-by-year stated strategy from primary sources.",
                "Add OpenClaw ingestion adapter after offline MVP is validated.",
            ],
        }
    )
    write_json(profile_path, profile)
    return written


def load_acquisitions(root: Path, acquirer: str) -> list[dict[str, Any]]:
    records = []
    for path in sorted((root / "acquisitions").glob(f"{acquirer}_*.json")):
        records.append(read_json(path))
    return records
