from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from .io import read_records
from .storage import write_json

CANDIDATE_TEMPLATE_VERSION = "1.0.0"

REQUIRED_CANDIDATE_FIELDS = (
    "company",
    "ticker",
    "therapeutic_area",
    "lead_asset",
    "development_stage",
    "candidate_source_url",
    "candidate_source_date",
    "evidence_summary",
    "evidence_confidence",
    "last_reviewed_date",
)

CANDIDATE_TEMPLATE_FIELDS = (
    "company",
    "ticker",
    "market_cap",
    "therapeutic_area",
    "lead_asset",
    "development_stage",
    "indication",
    "mechanism_of_action",
    "total_pipeline_programs",
    "platform_technology",
    "public_private_status",
    "pre_deal_observable_signals",
    "prior_partners",
    "estimated_deal_range",
    "strategic_rationale",
    "signal_notes",
    "candidate_source_url",
    "candidate_source_date",
    "candidate_source_quality",
    "clinical_data_source_url",
    "regulatory_source_url",
    "partnership_source_url",
    "market_data_source_url",
    "evidence_summary",
    "evidence_confidence",
    "last_reviewed_date",
    "review_status",
    "review_notes",
)

EXAMPLE_CANDIDATES = (
    {
        "company": "Artemis Oncology",
        "ticker": "ARTX",
        "market_cap": "$1.8B",
        "therapeutic_area": "Oncology",
        "lead_asset": "ART-101",
        "development_stage": "Phase 3",
        "indication": "Solid tumors",
        "mechanism_of_action": "Targeted radioligand therapy",
        "total_pipeline_programs": "1",
        "platform_technology": "false",
        "public_private_status": "public",
        "pre_deal_observable_signals": "Recent ASCO readout; Fast Track designation; stock down after financing",
        "prior_partners": "Merck",
        "estimated_deal_range": "$2B-$3B",
        "strategic_rationale": "Oncology fit with Novartis radioligand strategy",
        "signal_notes": "ASCO 2026 data package and FDA Fast Track",
        "candidate_source_url": "https://example.test/artx-company-profile",
        "candidate_source_date": "2026-05-15",
        "candidate_source_quality": "analyst_curated",
        "clinical_data_source_url": "https://example.test/artx-asco-abstract",
        "regulatory_source_url": "https://example.test/artx-fast-track",
        "partnership_source_url": "https://example.test/artx-merck-collaboration",
        "market_data_source_url": "https://example.test/artx-market-snapshot",
        "evidence_summary": "Late-stage oncology asset with regulatory and conference-data signals.",
        "evidence_confidence": "medium",
        "last_reviewed_date": "2026-05-15",
        "review_status": "ready_for_local_scoring",
        "review_notes": "Example row only; replace example.test sources before operating use.",
    },
    {
        "company": "CardiaNova Therapeutics",
        "ticker": "CDNV",
        "market_cap": "$3.4B",
        "therapeutic_area": "Cardiovascular",
        "lead_asset": "CNV-201",
        "development_stage": "Phase 3",
        "indication": "Dyslipidemia",
        "mechanism_of_action": "RNA-targeted lipid lowering",
        "total_pipeline_programs": "2",
        "platform_technology": "false",
        "public_private_status": "public",
        "pre_deal_observable_signals": "Phase 3 lipid data readout; valuation reset from 52-week high",
        "prior_partners": "Large pharma collaboration disclosed",
        "estimated_deal_range": "$4B-$6B",
        "strategic_rationale": "Cardiovascular fit with prior Novartis acquisition pattern",
        "signal_notes": "ORION-like cardiovascular profile",
        "candidate_source_url": "https://example.test/cdnv-company-profile",
        "candidate_source_date": "2026-05-15",
        "candidate_source_quality": "analyst_curated",
        "clinical_data_source_url": "https://example.test/cdnv-phase-3-data",
        "regulatory_source_url": "https://example.test/cdnv-regulatory-history",
        "partnership_source_url": "https://example.test/cdnv-partnering",
        "market_data_source_url": "https://example.test/cdnv-market-snapshot",
        "evidence_summary": "Late-stage cardiovascular candidate with partnership and valuation-reset signals.",
        "evidence_confidence": "medium",
        "last_reviewed_date": "2026-05-15",
        "review_status": "ready_for_local_scoring",
        "review_notes": "Example row only; replace example.test sources before operating use.",
    },
)


def candidate_template_payload() -> dict[str, Any]:
    return {
        "version": CANDIDATE_TEMPLATE_VERSION,
        "required_fields": list(REQUIRED_CANDIDATE_FIELDS),
        "fields": list(CANDIDATE_TEMPLATE_FIELDS),
        "unknown_value_policy": "Use blank, not_found, unknown, null, or n/a when evidence is unavailable.",
        "candidate_examples": [dict(row) for row in EXAMPLE_CANDIDATES],
    }


def write_candidate_templates(root: Path) -> dict[str, str]:
    inputs = root / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    csv_path = inputs / "candidate_template.csv"
    json_path = inputs / "candidate_template.json"

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CANDIDATE_TEMPLATE_FIELDS))
        writer.writeheader()
        writer.writerows(EXAMPLE_CANDIDATES)

    write_json(json_path, candidate_template_payload())
    return {"csv": str(csv_path), "json": str(json_path)}


def validate_candidate_records(path: Path) -> dict[str, Any]:
    records = read_records(path)
    missing_fields: list[dict[str, Any]] = []
    for index, record in enumerate(records, start=1):
        missing = [field for field in REQUIRED_CANDIDATE_FIELDS if record.get(field) is None]
        if missing:
            missing_fields.append({"row": index, "missing_required_fields": missing})
    return {
        "input": str(path),
        "template_version": CANDIDATE_TEMPLATE_VERSION,
        "record_count": len(records),
        "required_fields": list(REQUIRED_CANDIDATE_FIELDS),
        "missing_fields": missing_fields,
        "valid": not missing_fields,
    }
