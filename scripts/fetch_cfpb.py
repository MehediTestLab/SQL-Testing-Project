"""Fetch real US Federal CFPB unstructured consumer complaint narratives into local gitignored storage.

Original Source: Consumer Financial Protection Bureau (CFPB) Consumer Complaint Database
(U.S. Government Public Domain / CC0 1.0).
Retrieved via public Hugging Face Parquet archive mirror (has-text split) because live CFPB
narrative feeds moved to historical archives in late 2026.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import duckdb


PARQUET_URL = (
    "https://huggingface.co/api/datasets/BEE-spoke-data/"
    "consumer-finance-complaints/parquet/has-text/train/0.parquet"
)
DEFAULT_OUT = Path(__file__).resolve().parent.parent / "data" / "cfpb" / "cfpb_complaints.jsonl"


def fetch_cfpb_narratives(target_count: int = 10000, out_path: Path = DEFAULT_OUT) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(":memory:")
    try:
        conn.execute("INSTALL httpfs; LOAD httpfs;")
        rows = conn.execute(
            """
            SELECT
                CAST("Complaint ID" AS VARCHAR) AS complaint_id,
                CAST("Date received" AS VARCHAR) AS date_received,
                CAST("Date sent to company" AS VARCHAR) AS date_sent_to_company,
                CAST("Product" AS VARCHAR) AS product,
                CAST("Sub-product" AS VARCHAR) AS sub_product,
                CAST("Issue" AS VARCHAR) AS issue,
                CAST("Company" AS VARCHAR) AS company,
                CAST("State" AS VARCHAR) AS state,
                CAST("Submitted via" AS VARCHAR) AS submitted_via,
                CAST("Timely response?" AS VARCHAR) AS timely,
                CAST("Consumer complaint narrative" AS VARCHAR) AS complaint_what_happened
            FROM read_parquet(?)
            WHERE "Consumer complaint narrative" IS NOT NULL
              AND TRIM("Consumer complaint narrative") <> ''
            LIMIT ?
            """,
            [PARQUET_URL, target_count],
        ).fetchall()
    finally:
        conn.close()

    keys = [
        "complaint_id",
        "date_received",
        "date_sent_to_company",
        "product",
        "sub_product",
        "issue",
        "company",
        "state",
        "submitted_via",
        "timely",
        "complaint_what_happened",
    ]
    with out_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(dict(zip(keys, row)), ensure_ascii=False) + "\n")

    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch public CFPB unstructured complaint narratives.")
    parser.add_argument("--count", type=int, default=10000, help="Number of narratives to fetch (default: 10000)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output JSONL path (gitignored)")
    args = parser.parse_args()

    total = fetch_cfpb_narratives(target_count=args.count, out_path=args.out)
    print(f"Saved {total:,} CFPB unstructured complaint records to {args.out}")


if __name__ == "__main__":
    main()
