# Serverless SQL & Unstructured Data Quality Testing (DuckDB, Python & pytest)

Automated **serverless** QA framework validating both **structured relational SQL data** and **unstructured text/JSON data** using **DuckDB** (in-process SQL, RE2 regex, JSON operators, and BM25 Full-Text Search), **Python (`pandas`)**, and **`pytest`**—without provisioning external database or search servers.

> **Data Hygiene & Privacy Notice:** Zero raw public datasets are committed to this repository. All local dataset folders (`data/`) and data file extensions (`*.csv`, `*.json`, `*.jsonl`, `*.parquet`, `*.duckdb`) are strictly excluded via `.gitignore`. GitHub Actions CI executes the full test suite against lightweight synthetic fixtures generated in-memory.

---

## Project Architecture

- **`src/db.py`** — Serverless DuckDB loaders for the 9-table Olist relational schema and CFPB JSONL unstructured narratives (with BM25 FTS indexing).
- **`src/validators.py`** — Reusable SQL, RE2 regex, SHA-256 hash, JSON, and BM25 validation queries.
- **`src/synthetic_data.py`** — In-memory synthetic fixtures for zero-data CI/CD runs and negative defect-injection proofs.
- **`tests/test_structured_olist.py`** — Relational SQL QA: table completeness, PK uniqueness, FK referential integrity, non-negative prices, review domain bounds, lifecycle timestamp chronology, payment-to-order reconciliation, category translation coverage, and negative defect-injection test.
- **`tests/test_unstructured_cfpb.py`** — Unstructured text QA: narrative completeness, SHA-256 duplicate narrative audit, UTF-8/control-byte/HTML hygiene, RE2 regex PII leakage checks (SSN, credit card, email, phone), JSON metadata & date consistency, BM25 full-text search relevance, and negative PII/hygiene injection test.
- **`scripts/fetch_cfpb.py`** — Fetches public US Federal CFPB unstructured narratives via the official CFPB API into local gitignored `data/cfpb/`.
- **`scripts/generate_audit_report.py`** — Runs the serverless DuckDB audit engine (zero raw rows).
- **`scripts/generate_suite_reports.py`** — Generates the **Master Portfolio Hub (`reports/index.html`)** and 3 dedicated, zero-duplication Executive Dark Suite reports (`S01-TC01`–`S03-TC02`):
  - **Suite 01 (`reports/suite01_structured_olist_report.html`):** `S01-TC01`–`S01-TC05` (Structured Relational SQL — Kaggle Olist 9 Tables)
  - **Suite 02 (`reports/suite02_unstructured_cfpb_report.html`):** `S02-TC01`–`S02-TC04` (Unstructured Text, RE2 PII & BM25 Search — CFPB)
  - **Suite 03 (`reports/suite03_negative_defect_proof_report.html`):** `S03-TC01`–`S03-TC02` (Negative Defect-Injection Proofs)

---

## Quick Start

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. Run against synthetic fixtures (zero downloads required)
pytest --data-mode=synthetic -v

# 2. Fetch real US Federal CFPB unstructured narratives locally (gitignored)
python scripts/fetch_cfpb.py --count 10000

# 3. Fetch the 9 Kaggle Olist relational CSVs into data/olist/ (gitignored)
python scripts/fetch_olist.py

# 4. Run full automated QA suite against available real local datasets
pytest --data-mode=auto -v

# 5. Generate Suite-Scoped Executive Dark HTML reports & Master Hub (reports/index.html)
python scripts/generate_suite_reports.py
```

---

## Data Sources & Licensing Attribution

1. **CFPB Consumer Complaint Database** — Consumer Financial Protection Bureau (`https://www.consumerfinance.gov/data-research/consumer-complaints/`). U.S. Government Public Domain / API distributed under **CC0 1.0 Universal**.
2. **Brazilian E-Commerce Public Dataset by Olist** — Kaggle (`https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce`). Licensed under **CC BY-NC-SA 4.0** (non-commercial personal portfolio use; raw data not redistributed in this repository).
