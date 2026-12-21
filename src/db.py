"""Serverless DuckDB loader for structured (Olist) and unstructured (CFPB) datasets."""

from __future__ import annotations

from pathlib import Path
import duckdb


OLIST_TABLES: dict[str, str] = {
    "customers": "olist_customers_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}


def has_real_olist_data(olist_dir: Path) -> bool:
    """Return True if all 9 Kaggle Olist CSV files exist locally."""
    return all((olist_dir / filename).is_file() for filename in OLIST_TABLES.values())


def has_real_cfpb_data(cfpb_file: Path) -> bool:
    """Return True if the local CFPB JSONL file exists and is non-empty."""
    return cfpb_file.is_file() and cfpb_file.stat().st_size > 0


def connect_serverless(db_path: str = ":memory:") -> duckdb.DuckDBPyConnection:
    """Create a serverless in-process DuckDB connection."""
    return duckdb.connect(db_path)


def load_olist_from_csv_dir(
    conn: duckdb.DuckDBPyConnection, olist_dir: Path
) -> dict[str, int]:
    """Load all 9 Olist CSV files into DuckDB tables and return row counts."""
    counts: dict[str, int] = {}
    for table_name, filename in OLIST_TABLES.items():
        csv_path = (olist_dir / filename).resolve().as_posix()
        conn.execute(
            f"""
            CREATE OR REPLACE TABLE {table_name} AS
            SELECT * FROM read_csv_auto(?, header=true, ignore_errors=false)
            """,
            [csv_path],
        )
        counts[table_name] = conn.execute(
            f"SELECT COUNT(*) FROM {table_name}"
        ).fetchone()[0]
    return counts


def load_cfpb_from_jsonl(
    conn: duckdb.DuckDBPyConnection,
    cfpb_file: Path,
    build_fts_index: bool = True,
) -> int:
    """Load CFPB unstructured complaint JSONL records into DuckDB and optionally build BM25 FTS index."""
    jsonl_path = cfpb_file.resolve().as_posix()
    conn.execute(
        """
        CREATE OR REPLACE TABLE cfpb_raw AS
        SELECT * FROM read_json_auto(?, format='newline_delimited')
        """,
        [jsonl_path],
    )
    conn.execute(
        """
        CREATE OR REPLACE TABLE cfpb_complaints AS
        SELECT
            CAST(complaint_id AS VARCHAR) AS complaint_id,
            CAST(date_received AS VARCHAR) AS date_received,
            CAST(date_sent_to_company AS VARCHAR) AS date_sent_to_company,
            CAST(product AS VARCHAR) AS product,
            CAST(sub_product AS VARCHAR) AS sub_product,
            CAST(issue AS VARCHAR) AS issue,
            CAST(company AS VARCHAR) AS company,
            CAST(state AS VARCHAR) AS state,
            CAST(submitted_via AS VARCHAR) AS submitted_via,
            CAST(timely AS VARCHAR) AS timely,
            CAST(complaint_what_happened AS VARCHAR) AS narrative,
            to_json(
                {
                    'product': product,
                    'issue': issue,
                    'state': state,
                    'submitted_via': submitted_via,
                    'timely': timely
                }
            ) AS metadata_json
        FROM cfpb_raw
        """
    )
    if build_fts_index:
        conn.execute("INSTALL fts; LOAD fts;")
        conn.execute(
            """
            PRAGMA create_fts_index(
                'cfpb_complaints',
                'complaint_id',
                'narrative',
                overwrite=1
            )
            """
        )
    return conn.execute("SELECT COUNT(*) FROM cfpb_complaints").fetchone()[0]
