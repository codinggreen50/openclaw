from __future__ import annotations

from collections.abc import Callable
from collections import defaultdict
from pathlib import Path
from typing import Any

from .acquisitions import load_acquisitions
from .io import normalize_bool
from .storage import write_json


def _text(record: dict[str, Any], *fields: str) -> str:
    return " ".join(str(record.get(field) or "") for field in fields).lower()


def _explicit(record: dict[str, Any], key: str) -> bool | None:
    return normalize_bool(record.get(key))


def _contains_any(record: dict[str, Any], fields: tuple[str, ...], terms: tuple[str, ...]) -> bool:
    haystack = _text(record, *fields)
    return any(term in haystack for term in terms)


SignalDetector = Callable[[dict[str, Any]], bool]


def _field_text(record: dict[str, Any], field: str) -> str:
    return str(record.get(field) or "")


def _term_matches(record: dict[str, Any], field: str, terms: tuple[str, ...]) -> list[str]:
    value = _field_text(record, field).lower()
    return [term for term in terms if term in value]


def _evidence_from_explicit(record: dict[str, Any], key: str) -> list[dict[str, Any]]:
    if _explicit(record, key) is True:
        return [{"field": key, "value": record.get(key), "match_type": "explicit_boolean"}]
    return []


def _evidence_from_terms(record: dict[str, Any], fields: tuple[str, ...], terms: tuple[str, ...]) -> list[dict[str, Any]]:
    evidence = []
    for field in fields:
        matches = _term_matches(record, field, terms)
        if matches:
            evidence.append(
                {
                    "field": field,
                    "value": record.get(field),
                    "match_type": "keyword",
                    "matched_terms": matches,
                }
            )
    return evidence


def _evidence_from_pipeline_count(record: dict[str, Any]) -> list[dict[str, Any]]:
    value = str(record.get("total_pipeline_programs") or "").strip()
    if value in {"1", "2"}:
        return [{"field": "total_pipeline_programs", "value": record.get("total_pipeline_programs"), "match_type": "allowed_value"}]
    return []


SIGNAL_DEFINITIONS: dict[str, dict[str, Any]] = {
    "phase_2_or_phase_3_asset": {
        "name": "Phase 2 or Phase 3 asset",
        "explicit_key": "phase_2_or_phase_3_asset",
        "term_fields": ("development_stage",),
        "terms": ("phase 2", "phase ii", "phase 3", "phase iii"),
        "detect": lambda r: (_explicit(r, "phase_2_or_phase_3_asset") is True)
        or _contains_any(r, ("development_stage",), ("phase 2", "phase ii", "phase 3", "phase iii")),
    },
    "recent_clinical_data_readout": {
        "name": "Recent clinical data readout",
        "explicit_key": "recent_clinical_data_readout",
        "term_fields": ("pre_deal_observable_signals",),
        "terms": ("readout", "data", "asco", "ash", "esmo", "aha"),
        "detect": lambda r: (_explicit(r, "recent_clinical_data_readout") is True)
        or _contains_any(r, ("pre_deal_observable_signals",), ("readout", "data", "asco", "ash", "esmo", "aha")),
    },
    "fda_designation": {
        "name": "FDA designation",
        "explicit_key": "fda_designation",
        "term_fields": ("pre_deal_observable_signals",),
        "terms": ("breakthrough", "fast track", "orphan", "priority review"),
        "detect": lambda r: (_explicit(r, "fda_designation") is True)
        or _contains_any(r, ("pre_deal_observable_signals",), ("breakthrough", "fast track", "orphan", "priority review")),
    },
    "prior_partnership_large_pharma": {
        "name": "Prior partnership with large pharma",
        "explicit_key": "prior_partnership_large_pharma",
        "term_fields": ("prior_investors_partners", "pre_deal_observable_signals"),
        "terms": ("novartis", "roche", "pfizer", "merck", "sanofi", "astrazeneca", "gsk", "bms", "eli lilly", "large pharma"),
        "detect": lambda r: (_explicit(r, "prior_partnership_large_pharma") is True)
        or _contains_any(r, ("prior_investors_partners", "pre_deal_observable_signals"), ("novartis", "roche", "pfizer", "merck", "sanofi", "astrazeneca", "gsk", "bms", "eli lilly", "large pharma")),
    },
    "oncology_exposure": {
        "name": "Oncology exposure",
        "term_fields": ("therapeutic_area", "indication"),
        "terms": ("oncology", "cancer", "tumor", "haematology", "hematology"),
        "detect": lambda r: _contains_any(r, ("therapeutic_area", "indication"), ("oncology", "cancer", "tumor", "haematology", "hematology")),
    },
    "immunology_exposure": {
        "name": "Immunology exposure",
        "term_fields": ("therapeutic_area", "indication"),
        "terms": ("immunology", "autoimmune", "inflammation"),
        "detect": lambda r: _contains_any(r, ("therapeutic_area", "indication"), ("immunology", "autoimmune", "inflammation")),
    },
    "cardiovascular_exposure": {
        "name": "Cardiovascular exposure",
        "term_fields": ("therapeutic_area", "indication"),
        "terms": ("cardiovascular", "cardio", "heart", "lipid"),
        "detect": lambda r: _contains_any(r, ("therapeutic_area", "indication"), ("cardiovascular", "cardio", "heart", "lipid")),
    },
    "neuroscience_exposure": {
        "name": "Neuroscience exposure",
        "term_fields": ("therapeutic_area", "indication"),
        "terms": ("neuroscience", "neurology", "neuro", "psychiatry"),
        "detect": lambda r: _contains_any(r, ("therapeutic_area", "indication"), ("neuroscience", "neurology", "neuro", "psychiatry")),
    },
    "rare_disease_exposure": {
        "name": "Rare disease exposure",
        "term_fields": ("therapeutic_area", "indication", "pre_deal_observable_signals"),
        "terms": ("rare disease", "orphan"),
        "detect": lambda r: _contains_any(r, ("therapeutic_area", "indication", "pre_deal_observable_signals"), ("rare disease", "orphan")),
    },
    "single_or_two_asset_company": {
        "name": "Single-asset or two-asset company",
        "explicit_key": "single_or_two_asset_company",
        "allowed_pipeline_program_counts": ("1", "2"),
        "detect": lambda r: (_explicit(r, "single_or_two_asset_company") is True)
        or str(r.get("total_pipeline_programs") or "").strip() in {"1", "2"},
    },
    "public_company": {
        "name": "Public company",
        "explicit_key": "public_company",
        "term_fields": ("public_private_status",),
        "terms": ("public", "listed", "nasdaq", "nyse"),
        "detect": lambda r: (_explicit(r, "public_company") is True)
        or _contains_any(r, ("public_private_status",), ("public", "listed", "nasdaq", "nyse")),
    },
    "platform_technology": {
        "name": "Platform technology",
        "explicit_key": "platform_technology",
        "term_fields": ("platform_technology", "stated_rationale", "mechanism_of_action"),
        "terms": ("platform", "technology", "engine"),
        "detect": lambda r: (_explicit(r, "platform_technology") is True)
        or _contains_any(r, ("platform_technology", "stated_rationale", "mechanism_of_action"), ("platform", "technology", "engine")),
    },
    "valuation_reset": {
        "name": "Valuation reset if market data exists",
        "explicit_key": "valuation_reset",
        "term_fields": ("pre_deal_observable_signals",),
        "terms": ("valuation reset", "stock down", "52-week high", "selloff"),
        "detect": lambda r: (_explicit(r, "valuation_reset") is True)
        or _contains_any(r, ("pre_deal_observable_signals",), ("valuation reset", "stock down", "52-week high", "selloff")),
    },
    "prior_acquisition_rumor": {
        "name": "Prior acquisition rumor if provided",
        "explicit_key": "prior_acquisition_rumor",
        "term_fields": ("pre_deal_observable_signals",),
        "terms": ("rumor", "approach", "takeover", "m&a"),
        "detect": lambda r: (_explicit(r, "prior_acquisition_rumor") is True)
        or _contains_any(r, ("pre_deal_observable_signals",), ("rumor", "approach", "takeover", "m&a")),
    },
    "strategic_fit_nvs": {
        "name": "Strategic fit with NVS profile",
        "explicit_key": "strategic_fit_nvs",
        "term_fields": ("stated_rationale", "therapeutic_area"),
        "terms": ("novartis", "oncology", "immunology", "cardiovascular", "neuroscience", "rare disease", "radioligand"),
        "detect": lambda r: (_explicit(r, "strategic_fit_nvs") is True)
        or _contains_any(r, ("stated_rationale", "therapeutic_area"), ("novartis", "oncology", "immunology", "cardiovascular", "neuroscience", "rare disease", "radioligand")),
    },
}


def signal_evidence(record: dict[str, Any], key: str) -> list[dict[str, Any]]:
    definition = SIGNAL_DEFINITIONS[key]
    if not definition["detect"](record):
        return []

    evidence: list[dict[str, Any]] = []
    if explicit_key := definition.get("explicit_key"):
        evidence.extend(_evidence_from_explicit(record, explicit_key))
    if fields := definition.get("term_fields"):
        evidence.extend(_evidence_from_terms(record, fields, definition.get("terms", ())))
    if definition.get("allowed_pipeline_program_counts"):
        evidence.extend(_evidence_from_pipeline_count(record))
    if evidence:
        return evidence
    return [{"field": "record", "value": record.get("id") or record.get("target_name"), "match_type": "detector"}]


def weight_for_frequency(frequency: float) -> float:
    if frequency >= 0.67:
        return 0.9
    if frequency >= 0.34:
        return 0.6
    if frequency > 0:
        return 0.3
    return 0.0


def _signal_summary(key: str, definition: dict[str, Any], records: list[dict[str, Any]], *, acquirer: str, scope: str) -> dict[str, Any]:
    total = len(records)
    supporting_records = [record for record in records if definition["detect"](record)]
    supporting_ids = [record["id"] for record in supporting_records]
    frequency = round(len(supporting_ids) / total, 4) if total else 0.0
    return {
        "key": key,
        "signal_name": definition["name"],
        "count": len(supporting_ids),
        "frequency": frequency,
        "supporting_acquisition_ids": supporting_ids,
        "supporting_evidence": [
            {
                "acquisition_id": record["id"],
                "target_name": record.get("target_name"),
                "evidence": signal_evidence(record, key),
            }
            for record in supporting_records
        ],
        "scope": scope,
        "initial_weight": weight_for_frequency(frequency),
    }


def mine_signals(root: Path, acquirer: str = "NVS") -> dict[str, Any]:
    acquisitions = load_acquisitions(root, acquirer)
    total = len(acquisitions)
    signals = [
        _signal_summary(key, definition, acquisitions, acquirer=acquirer, scope=f"{acquirer}-specific")
        for key, definition in SIGNAL_DEFINITIONS.items()
    ]
    by_record_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in acquisitions:
        by_record_type[str(record.get("record_type") or "not_found")].append(record)
    record_type_breakdown = {}
    for record_type, records in sorted(by_record_type.items()):
        record_type_breakdown[record_type] = {
            "historical_acquisition_count": len(records),
            "signals": [
                _signal_summary(
                    key,
                    definition,
                    records,
                    acquirer=acquirer,
                    scope=f"{acquirer}-specific:{record_type}",
                )
                for key, definition in SIGNAL_DEFINITIONS.items()
            ],
        }
    index = {
        "version": 3,
        "acquirer": acquirer,
        "historical_acquisition_count": total,
        "signals": signals,
        "record_type_breakdown": record_type_breakdown,
        "weighting_method": "0.9 for >=67% frequency, 0.6 for >=34%, 0.3 for >0%, 0.0 otherwise.",
        "todos": ["Add manual weight overrides.", "Add cross-acquirer signal scopes after future expansion."],
    }
    write_json(root / "signals" / "signal_index.json", index)
    return index
