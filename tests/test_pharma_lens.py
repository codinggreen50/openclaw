from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pharma_lens.acquisitions import ingest_acquisitions
from pharma_lens.candidates import (
    CANDIDATE_TEMPLATE_FIELDS,
    REQUIRED_CANDIDATE_FIELDS,
    validate_candidate_records,
    write_candidate_templates,
)
from pharma_lens.scoring import generate_hypotheses, score_candidates
from pharma_lens.signals import SIGNAL_DEFINITIONS, mine_signals, signal_evidence
from pharma_lens.storage import ensure_store
from pharma_lens.validation import record_outcome


class PharmaLensMvpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        ensure_store(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_csv(self, path: Path, rows: list[dict[str, str]]) -> None:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    def test_end_to_end_offline_mvp(self) -> None:
        acquisitions = self.root / "inputs" / "nvs.csv"
        self.write_csv(
            acquisitions,
            [
                {
                    "id": "001",
                    "target_name": "Alpha Bio",
                    "announcement_date": "2024-01-01",
                    "development_stage": "Phase 3",
                    "therapeutic_area": "Oncology",
                    "public_private_status": "public",
                    "pre_deal_observable_signals": "ASCO readout; Fast Track",
                    "prior_investors_partners": "Merck",
                    "total_pipeline_programs": "1",
                    "platform_technology": "false",
                    "record_type": "company_acquisition",
                    "source_quality": "primary",
                    "close_date_confidence": "exact",
                    "announcement_source_url": "https://example.test/alpha-announcement",
                    "completion_source_url": "https://example.test/alpha-close",
                },
                {
                    "id": "002",
                    "target_name": "Beta Cardio",
                    "announcement_date": "2024-02-01",
                    "development_stage": "Phase 2",
                    "therapeutic_area": "Cardiovascular",
                    "public_private_status": "private",
                    "pre_deal_observable_signals": "Phase 2 data readout",
                    "prior_investors_partners": "not_found",
                    "total_pipeline_programs": "2",
                    "platform_technology": "true",
                    "record_type": "company_acquisition",
                    "source_quality": "primary",
                    "close_date_confidence": "exact",
                    "announcement_source_url": "https://example.test/beta-announcement",
                    "completion_source_url": "https://example.test/beta-close",
                },
                {
                    "id": "003",
                    "target_name": "Gamma Asset",
                    "announcement_date": "2024-03-01",
                    "development_stage": "approved",
                    "therapeutic_area": "Ophthalmology",
                    "public_private_status": "asset_transaction",
                    "pre_deal_observable_signals": "approved asset acquisition",
                    "prior_investors_partners": "not_found",
                    "total_pipeline_programs": "not_found",
                    "platform_technology": "false",
                    "record_type": "asset_acquisition",
                    "source_quality": "primary",
                    "close_date_confidence": "exact",
                    "announcement_source_url": "https://example.test/gamma-announcement",
                    "completion_source_url": "https://example.test/gamma-close",
                },
            ],
        )

        written = ingest_acquisitions(self.root, acquisitions, "NVS")
        self.assertEqual(len(written), 3)
        self.assertTrue((self.root / "acquirers" / "NVS.json").exists())
        first_record = json.loads(written[0].read_text(encoding="utf-8"))
        self.assertEqual(first_record["record_type"], "company_acquisition")
        self.assertEqual(first_record["source_quality"], "primary")
        self.assertEqual(first_record["close_date_confidence"], "exact")
        self.assertEqual(first_record["announcement_source_url"], "https://example.test/alpha-announcement")
        self.assertEqual(first_record["completion_source_url"], "https://example.test/alpha-close")

        signal_index = mine_signals(self.root, "NVS")
        phase_signal = next(signal for signal in signal_index["signals"] if signal["key"] == "phase_2_or_phase_3_asset")
        self.assertEqual(phase_signal["count"], 2)
        self.assertEqual(phase_signal["initial_weight"], 0.6)
        self.assertEqual(signal_index["version"], 3)
        self.assertEqual(
            phase_signal["supporting_evidence"][0]["evidence"][0],
            {
                "field": "development_stage",
                "value": "Phase 3",
                "match_type": "keyword",
                "matched_terms": ["phase 3"],
            },
        )
        self.assertEqual(signal_index["record_type_breakdown"]["company_acquisition"]["historical_acquisition_count"], 2)
        self.assertEqual(signal_index["record_type_breakdown"]["asset_acquisition"]["historical_acquisition_count"], 1)
        company_phase_signal = next(
            signal
            for signal in signal_index["record_type_breakdown"]["company_acquisition"]["signals"]
            if signal["key"] == "phase_2_or_phase_3_asset"
        )
        asset_phase_signal = next(
            signal
            for signal in signal_index["record_type_breakdown"]["asset_acquisition"]["signals"]
            if signal["key"] == "phase_2_or_phase_3_asset"
        )
        self.assertEqual(company_phase_signal["frequency"], 1.0)
        self.assertEqual(asset_phase_signal["frequency"], 0.0)

        candidates = self.root / "inputs" / "candidates.csv"
        self.write_csv(
            candidates,
            [
                {
                    "company": "Gamma Oncology",
                    "ticker": "GMM",
                    "market_cap": "$2B",
                    "therapeutic_area": "Oncology",
                    "lead_asset": "GMM-1",
                    "development_stage": "Phase 3",
                    "total_pipeline_programs": "1",
                    "platform_technology": "false",
                    "pre_deal_observable_signals": "ASCO readout; Fast Track; stock down from 52-week high",
                    "prior_partners": "Pfizer",
                    "estimated_deal_range": "$2B-$4B",
                    "signal_notes": "structured sample",
                }
            ],
        )
        active = score_candidates(self.root, candidates, "NVS")
        self.assertEqual(len(active["candidates"]), 1)
        self.assertGreaterEqual(active["candidates"][0]["score"], 0.55)
        self.assertEqual(active["candidate_source_file"], str(candidates))
        self.assertEqual(active["candidate_source_sha256"], hashlib.sha256(candidates.read_bytes()).hexdigest())
        self.assertEqual(active["signal_index_version"], 3)
        self.assertEqual(active["generator_version"], "1.1.0")
        scored_phase = next(signal for signal in active["candidates"][0]["signals_fired"] if signal["key"] == "phase_2_or_phase_3_asset")
        self.assertEqual(scored_phase["evidence"][0]["field"], "development_stage")

        hypotheses = generate_hypotheses(self.root, threshold=0.55, created_date=date(2026, 5, 5))
        self.assertEqual(len(hypotheses), 1)
        payload = json.loads(hypotheses[0].read_text(encoding="utf-8"))
        self.assertEqual(payload["generator"]["name"], "pharma_lens.generate_hypotheses")
        self.assertEqual(payload["generator"]["version"], "1.1.0")
        self.assertEqual(payload["provenance"]["candidate_source_file"], str(candidates))
        self.assertEqual(payload["provenance"]["input_snapshot_sha256"], hashlib.sha256(candidates.read_bytes()).hexdigest())
        self.assertEqual(payload["provenance"]["scoring_generator_version"], "1.1.0")
        self.assertEqual(payload["provenance"]["signal_index_version"], 3)
        self.assertEqual(payload["provenance"]["watchlist_file"], "watchlist/active.json")
        self.assertEqual(payload["hypothesis"]["most_likely_acquirer"], "Novartis/NVS")
        self.assertIsNone(payload["outcome"])

        repeat = generate_hypotheses(self.root, threshold=0.55, created_date=date(2026, 5, 5))
        self.assertEqual(repeat, [])

        before = hypotheses[0].read_text(encoding="utf-8")
        outcome = record_outcome(
            self.root,
            hypothesis_id=payload["id"],
            outcome="acquired",
            outcome_date=date(2027, 1, 15),
            notes="Validation test outcome.",
        )
        after = hypotheses[0].read_text(encoding="utf-8")
        self.assertEqual(before, after)
        self.assertEqual(outcome["hypothesis_id"], payload["id"])
        self.assertEqual(outcome["hypothesis_file"], str(hypotheses[0].relative_to(self.root)))

        outcomes_payload = json.loads((self.root / "validation" / "outcomes.json").read_text(encoding="utf-8"))
        self.assertEqual(outcomes_payload["version"], 1)
        self.assertEqual(len(outcomes_payload["outcomes"]), 1)
        self.assertEqual(outcomes_payload["outcomes"][0]["outcome"], "acquired")

        performance = json.loads((self.root / "validation" / "model_performance.json").read_text(encoding="utf-8"))
        self.assertEqual(performance["total_outcomes_recorded"], 1)
        self.assertEqual(performance["total_resolved_outcomes"], 1)
        self.assertEqual(performance["outcome_counts"], {"acquired": 1})
        self.assertEqual(performance["hit_rate"], 1.0)

    def test_signal_evidence_for_each_detector(self) -> None:
        record = {
            "id": "SIG-001",
            "target_name": "Signal Bio",
            "development_stage": "Phase II",
            "therapeutic_area": "Oncology; Immunology; Cardiovascular; Neuroscience; Rare Disease",
            "indication": "cancer autoimmune heart neuro orphan",
            "public_private_status": "NASDAQ listed public company",
            "pre_deal_observable_signals": "ASCO data readout; breakthrough; stock down from 52-week high; takeover rumor",
            "prior_investors_partners": "Pfizer and large pharma",
            "total_pipeline_programs": "2",
            "platform_technology": "true",
            "stated_rationale": "Novartis oncology radioligand technology platform fit",
            "mechanism_of_action": "discovery engine",
        }

        for key, definition in SIGNAL_DEFINITIONS.items():
            with self.subTest(key=key):
                self.assertTrue(definition["detect"](record))
                self.assertTrue(signal_evidence(record, key))

    def test_signal_evidence_is_empty_for_non_matching_detector(self) -> None:
        record = {
            "id": "SIG-002",
            "target_name": "Quiet Bio",
            "development_stage": "Preclinical",
            "therapeutic_area": "Dermatology",
            "pre_deal_observable_signals": "not_found",
            "prior_investors_partners": "not_found",
            "total_pipeline_programs": "4",
            "platform_technology": "false",
            "public_private_status": "private",
        }

        self.assertFalse(SIGNAL_DEFINITIONS["phase_2_or_phase_3_asset"]["detect"](record))
        self.assertEqual(signal_evidence(record, "phase_2_or_phase_3_asset"), [])

    def test_candidate_template_fields_and_validation(self) -> None:
        written = write_candidate_templates(self.root)
        csv_path = Path(written["csv"])
        json_path = Path(written["json"])

        self.assertTrue(csv_path.exists())
        self.assertTrue(json_path.exists())

        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            self.assertEqual(reader.fieldnames, list(CANDIDATE_TEMPLATE_FIELDS))
            rows = list(reader)

        self.assertEqual(len(rows), 2)
        for field in REQUIRED_CANDIDATE_FIELDS:
            self.assertTrue(rows[0][field])

        payload = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["version"], "1.0.0")
        self.assertEqual(payload["required_fields"], list(REQUIRED_CANDIDATE_FIELDS))
        self.assertEqual(payload["fields"], list(CANDIDATE_TEMPLATE_FIELDS))

        validation = validate_candidate_records(csv_path)
        self.assertTrue(validation["valid"])
        self.assertEqual(validation["record_count"], 2)
        self.assertEqual(validation["missing_fields"], [])

        incomplete = self.root / "inputs" / "incomplete_candidates.csv"
        self.write_csv(
            incomplete,
            [
                {
                    "company": "Missing Evidence Bio",
                    "ticker": "MEB",
                    "therapeutic_area": "Oncology",
                    "lead_asset": "MEB-1",
                    "development_stage": "Phase 2",
                    "candidate_source_url": "",
                    "candidate_source_date": "",
                    "evidence_summary": "",
                    "evidence_confidence": "",
                    "last_reviewed_date": "",
                }
            ],
        )
        invalid = validate_candidate_records(incomplete)
        self.assertFalse(invalid["valid"])
        self.assertEqual(invalid["missing_fields"][0]["row"], 1)
        self.assertIn("candidate_source_url", invalid["missing_fields"][0]["missing_required_fields"])

    def test_operating_candidate_scaffold_is_blank_with_canonical_header(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        scaffold = repo_root / "inputs" / "candidates_operating_2026-05-21.csv"

        with scaffold.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)

        self.assertEqual(reader.fieldnames, list(CANDIDATE_TEMPLATE_FIELDS))
        self.assertEqual(rows, [])

        validation = validate_candidate_records(scaffold)
        self.assertTrue(validation["valid"])
        self.assertEqual(validation["record_count"], 0)
        self.assertEqual(validation["missing_fields"], [])


if __name__ == "__main__":
    unittest.main()
