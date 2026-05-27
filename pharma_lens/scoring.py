from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .io import read_records
from .signals import SIGNAL_DEFINITIONS, signal_evidence
from .storage import next_sequence_id, read_json, slugify, write_json

SCORING_GENERATOR_VERSION = "1.1.0"
HYPOTHESIS_GENERATOR_VERSION = "1.1.0"


def _file_sha256(path: Path) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _candidate_ticker(candidate: dict[str, Any]) -> str:
    return str(candidate.get("ticker") or candidate.get("symbol") or "NA").upper()


def _candidate_company(candidate: dict[str, Any]) -> str:
    return str(candidate.get("company") or candidate.get("company_name") or candidate.get("name") or "not_found")


def _candidate_subject(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "company": _candidate_company(candidate),
        "ticker": _candidate_ticker(candidate),
        "market_cap": candidate.get("market_cap"),
        "therapeutic_area": candidate.get("therapeutic_area"),
        "lead_asset": candidate.get("lead_asset"),
        "development_stage": candidate.get("development_stage"),
    }


def _candidate_record(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        **candidate,
        "target_name": _candidate_company(candidate),
        "public_private_status": candidate.get("public_private_status") or "public",
        "stated_rationale": candidate.get("strategic_rationale") or candidate.get("stated_rationale"),
        "pre_deal_observable_signals": candidate.get("pre_deal_observable_signals") or candidate.get("observable_signals"),
        "prior_investors_partners": candidate.get("prior_investors_partners") or candidate.get("prior_partners"),
    }


def score_candidate(candidate: dict[str, Any], signal_index: dict[str, Any]) -> dict[str, Any]:
    record = _candidate_record(candidate)
    fired = []
    total_weight = 0.0
    fired_weight = 0.0
    indexed_signals = {signal["key"]: signal for signal in signal_index.get("signals", [])}
    for key, historical_signal in indexed_signals.items():
        weight = float(historical_signal.get("initial_weight") or 0.0)
        if weight <= 0:
            continue
        total_weight += weight
        detector = SIGNAL_DEFINITIONS[key]["detect"]
        if detector(record):
            fired_weight += weight
            fired.append(
                {
                    "key": key,
                    "signal": historical_signal["signal_name"],
                    "historical_frequency": historical_signal["frequency"],
                    "weight": weight,
                    "observed": candidate.get(f"{key}_observed") or candidate.get("signal_notes") or "present in structured candidate input",
                    "evidence": signal_evidence(record, key),
                }
            )
    score = round(fired_weight / total_weight, 4) if total_weight else 0.0
    return {
        "company": _candidate_company(candidate),
        "ticker": _candidate_ticker(candidate),
        "score": score,
        "signals_fired": fired,
        "subject": _candidate_subject(candidate),
        "raw_input": candidate,
    }


def score_candidates(root: Path, input_path: Path, acquirer: str = "NVS") -> dict[str, Any]:
    signal_index = read_json(root / "signals" / "signal_index.json", default={}) or {}
    candidates = read_records(input_path)
    scored = [score_candidate(candidate, signal_index) for candidate in candidates]
    scored.sort(key=lambda item: (-item["score"], item["ticker"], item["company"]))
    active = {
        "acquirer": acquirer,
        "candidate_source_file": str(input_path),
        "candidate_source_sha256": _file_sha256(input_path),
        "generated_from": str(input_path),
        "generator_version": SCORING_GENERATOR_VERSION,
        "signal_index_version": signal_index.get("version"),
        "candidates": scored,
        "todos": ["Add weekly tracker and validation archive after MVP.", "Add OpenClaw candidate sourcing later."],
    }
    write_json(root / "watchlist" / "active.json", active)
    return active


def _hypothesis_statement(entry: dict[str, Any], acquirer: str, months: int) -> str:
    subject = entry["subject"]
    company = subject["company"]
    fired_names = ", ".join(signal["signal"] for signal in entry["signals_fired"][:3])
    reason = fired_names or "limited structured signals"
    return (
        f"We predict {company} is an acquisition candidate for Novartis/{acquirer} within "
        f"{months} months because its structured profile matches historical {acquirer} acquisition signals: {reason}."
    )


def _rationale(entry: dict[str, Any]) -> str:
    if not entry["signals_fired"]:
        return "No weighted historical signals fired in the current structured input."
    return "Weighted signals fired: " + "; ".join(
        f"{signal['signal']} (weight {signal['weight']}, historical frequency {signal['historical_frequency']})"
        for signal in entry["signals_fired"]
    )


def generate_hypotheses(
    root: Path,
    *,
    threshold: float = 0.55,
    acquirer: str = "NVS",
    created_date: date | None = None,
    horizon_months: int = 18,
) -> list[Path]:
    created_date = created_date or date.today()
    active_path = root / "watchlist" / "active.json"
    active = read_json(active_path, default={"candidates": []}) or {"candidates": []}
    signal_index = read_json(root / "signals" / "signal_index.json", default={}) or {}
    candidate_source_file = active.get("candidate_source_file") or active.get("generated_from")
    candidate_source_path = Path(candidate_source_file) if candidate_source_file else None
    if candidate_source_path and not candidate_source_path.is_absolute():
        candidate_source_path = root / candidate_source_path
    input_snapshot_hash = active.get("candidate_source_sha256") or (
        _file_sha256(candidate_source_path) if candidate_source_path else None
    )
    existing_ids = [path.stem.split("_", 1)[0].replace("HYP-", "HYP-") for path in (root / "hypotheses").glob("HYP-*.json")]
    written: list[Path] = []
    for entry in active.get("candidates", []):
        if float(entry.get("score") or 0.0) < threshold:
            entry["hypothesis_status"] = "watch_not_ready"
            continue
        ticker = entry["ticker"]
        date_token = created_date.isoformat()
        if entry.get("hypothesis_id"):
            continue
        existing_for_candidate = sorted((root / "hypotheses").glob(f"HYP-*_{slugify(ticker)}_*.json"))
        if existing_for_candidate:
            entry["hypothesis_id"] = read_json(existing_for_candidate[0]).get("id")
            entry["hypothesis_file"] = str(existing_for_candidate[0].relative_to(root))
            entry["hypothesis_status"] = "active"
            continue
        hyp_id = next_sequence_id(existing_ids, "HYP")
        existing_ids.append(hyp_id)
        expiry = created_date + timedelta(days=round(horizon_months * 30.4375))
        hypothesis = {
            "id": hyp_id,
            "created_date": date_token,
            "generator": {
                "name": "pharma_lens.generate_hypotheses",
                "version": HYPOTHESIS_GENERATOR_VERSION,
            },
            "provenance": {
                "candidate_source_file": candidate_source_file,
                "input_snapshot_sha256": input_snapshot_hash,
                "scoring_generator_version": active.get("generator_version"),
                "signal_index_version": active.get("signal_index_version") or signal_index.get("version"),
                "watchlist_file": str(active_path.relative_to(root)),
            },
            "status": "active",
            "subject": entry["subject"],
            "hypothesis": {
                "statement": _hypothesis_statement(entry, acquirer, horizon_months),
                "most_likely_acquirer": f"Novartis/{acquirer}",
                "other_possible_acquirers": [],
                "estimated_deal_range": entry["raw_input"].get("estimated_deal_range"),
                "conviction": entry["score"],
                "conviction_rationale": _rationale(entry),
            },
            "signals_fired": [
                {
                    "signal": signal["signal"],
                    "observed": signal["observed"],
                    "historical_hit_rate": signal["historical_frequency"],
                }
                for signal in entry["signals_fired"]
            ],
            "invalidation_conditions": [
                "Lead asset fails a primary clinical endpoint.",
                "Company signs an exclusive licensing or acquisition-limiting partnership.",
                "Company raises independent long-duration financing that reduces near-term sale pressure.",
            ],
            "time_horizon": f"{horizon_months} months from creation date",
            "expiry_date": expiry.isoformat(),
            "outcome": None,
        }
        path = root / "hypotheses" / f"{hyp_id}_{slugify(ticker)}_{date_token}.json"
        write_json(path, hypothesis, overwrite=False)
        entry["hypothesis_id"] = hyp_id
        entry["hypothesis_file"] = str(path.relative_to(root))
        entry["hypothesis_status"] = "active"
        written.append(path)
    write_json(active_path, active)
    return written
