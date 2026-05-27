# OpenClaw Public Starter

OpenClaw Public Starter is a local-first, offline MVP for structured signal mining and hypothesis generation.

The current public package includes the PHARMA-LENS prototype: a deterministic Python CLI that ingests acquisition records, mines repeatable signals, scores candidate companies, and writes immutable hypothesis files for manual review.

This repository intentionally avoids live integrations. It does not include API keys, Discord automation, scheduled jobs, paid provider calls, trading actions, or production deployment state.

## Requirements

- Python 3.11+

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
```

## Quick Start

Initialize a local workspace:

```bash
python3 -m pharma_lens init
```

Write candidate templates:

```bash
python3 -m pharma_lens write-candidate-template
```

Run the tests:

```bash
python3 -m unittest discover -s tests
```

## CLI Commands

```bash
python3 -m pharma_lens ingest-nvs --input inputs/nvs_acquisitions.csv
python3 -m pharma_lens mine-signals --acquirer NVS
python3 -m pharma_lens validate-candidates --input inputs/candidates.csv
python3 -m pharma_lens score-candidates --input inputs/candidates.csv --acquirer NVS
python3 -m pharma_lens generate-hypotheses --threshold 0.55 --created-date 2026-05-05
```

## Repository Boundary

This public repo is a cleaned release starter. Private reports, local `.env` files, provider logs, live approval artifacts, and machine-specific deployment state are intentionally excluded.

## License

No open-source license has been selected yet. Until a license is added, all rights are reserved by the repository owner.
