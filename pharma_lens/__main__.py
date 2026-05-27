from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from .acquisitions import ingest_acquisitions
from .candidates import validate_candidate_records, write_candidate_templates
from .scoring import generate_hypotheses, score_candidates
from .signals import mine_signals
from .storage import ensure_store
from .validation import VALID_OUTCOMES, record_outcome


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pharma_lens", description="PHARMA-LENS offline MVP CLI")
    parser.add_argument("--root", default=".", help="Filesystem store root. Defaults to current directory.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Create local PHARMA-LENS folders")

    ingest = subparsers.add_parser("ingest-nvs", help="Ingest structured Novartis acquisitions from CSV or JSON")
    ingest.add_argument("--input", required=True, type=Path)

    mine = subparsers.add_parser("mine-signals", help="Mine acquisition signal frequencies")
    mine.add_argument("--acquirer", default="NVS")

    score = subparsers.add_parser("score-candidates", help="Score candidate companies from CSV or JSON")
    score.add_argument("--input", required=True, type=Path)
    score.add_argument("--acquirer", default="NVS")

    subparsers.add_parser("write-candidate-template", help="Write candidate CSV and JSON templates with example rows")

    validate_candidates = subparsers.add_parser("validate-candidates", help="Validate required candidate template fields")
    validate_candidates.add_argument("--input", required=True, type=Path)

    hyp = subparsers.add_parser("generate-hypotheses", help="Generate immutable hypotheses above threshold")
    hyp.add_argument("--threshold", default=0.55, type=float)
    hyp.add_argument("--acquirer", default="NVS")
    hyp.add_argument("--created-date", type=date.fromisoformat)

    outcome = subparsers.add_parser("record-outcome", help="Record a manual hypothesis outcome locally")
    outcome.add_argument("--hypothesis-id", required=True)
    outcome.add_argument("--outcome", required=True, choices=sorted(VALID_OUTCOMES))
    outcome.add_argument("--outcome-date", required=True, type=date.fromisoformat)
    outcome.add_argument("--notes")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    root = Path(args.root).resolve()
    ensure_store(root)

    if args.command == "init":
        print(f"Initialized PHARMA-LENS store at {root}")
    elif args.command == "ingest-nvs":
        written = ingest_acquisitions(root, args.input, "NVS")
        print(f"Ingested {len(written)} NVS acquisitions")
    elif args.command == "mine-signals":
        index = mine_signals(root, args.acquirer)
        print(f"Mined {len(index['signals'])} signals from {index['historical_acquisition_count']} acquisitions")
    elif args.command == "score-candidates":
        active = score_candidates(root, args.input, args.acquirer)
        print(f"Scored {len(active['candidates'])} candidates")
    elif args.command == "write-candidate-template":
        written = write_candidate_templates(root)
        print(f"Wrote candidate templates: {written['csv']}, {written['json']}")
    elif args.command == "validate-candidates":
        result = validate_candidate_records(args.input)
        print(f"Validated {result['record_count']} candidate records: valid={result['valid']}")
        if result["missing_fields"]:
            for issue in result["missing_fields"]:
                print(f"Row {issue['row']} missing: {', '.join(issue['missing_required_fields'])}")
    elif args.command == "generate-hypotheses":
        written = generate_hypotheses(
            root,
            threshold=args.threshold,
            acquirer=args.acquirer,
            created_date=args.created_date,
        )
        print(f"Generated {len(written)} hypotheses")
    elif args.command == "record-outcome":
        record = record_outcome(
            root,
            hypothesis_id=args.hypothesis_id,
            outcome=args.outcome,
            outcome_date=args.outcome_date,
            notes=args.notes,
        )
        print(f"Recorded outcome for {record['hypothesis_id']}: {record['outcome']}")
    else:
        parser.error(f"Unknown command: {args.command}")


if __name__ == "__main__":
    main()
