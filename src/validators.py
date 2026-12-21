"""Reusable serverless DuckDB SQL, RE2 regex, and BM25 FTS validation queries."""

from __future__ import annotations

import duckdb


# -------------------------
# STRUCTURED (OLIST) CHECKS
# -------------------------

def olist_table_counts(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    tables = [
        "customers",
        "orders",
        "order_items",
        "order_payments",
        "order_reviews",
        "products",
        "sellers",
        "geolocation",
        "category_translation",
    ]
    return {
        t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in tables
    }


def count_duplicate_pks(conn: duckdb.DuckDBPyConnection, table: str, pk_cols: list[str]) -> int:
    cols = ", ".join(pk_cols)
    sql = f"""
        SELECT COUNT(*) FROM (
            SELECT {cols}, COUNT(*) AS cnt
            FROM {table}
            GROUP BY {cols}
            HAVING COUNT(*) > 1
        )
    """
    return conn.execute(sql).fetchone()[0]


def count_orphan_fk(
    conn: duckdb.DuckDBPyConnection,
    child_table: str,
    child_col: str,
    parent_table: str,
    parent_col: str,
) -> int:
    sql = f"""
        SELECT COUNT(*)
        FROM {child_table} c
        LEFT JOIN {parent_table} p
            ON c.{child_col} = p.{parent_col}
        WHERE c.{child_col} IS NOT NULL
          AND p.{parent_col} IS NULL
    """
    return conn.execute(sql).fetchone()[0]


def count_negative_or_zero_prices(conn: duckdb.DuckDBPyConnection) -> int:
    return conn.execute(
        """
        SELECT COUNT(*)
        FROM order_items
        WHERE price <= 0 OR freight_value < 0
        """
    ).fetchone()[0]


def count_timestamp_anomalies(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Check invalid chronological ordering on order lifecycle timestamps."""
    approved_before_purchase = conn.execute(
        """
        SELECT COUNT(*)
        FROM orders
        WHERE order_approved_at IS NOT NULL
          AND order_purchase_timestamp IS NOT NULL
          AND CAST(order_approved_at AS TIMESTAMP) < CAST(order_purchase_timestamp AS TIMESTAMP)
        """
    ).fetchone()[0]

    delivered_before_purchase = conn.execute(
        """
        SELECT COUNT(*)
        FROM orders
        WHERE order_delivered_customer_date IS NOT NULL
          AND order_purchase_timestamp IS NOT NULL
          AND CAST(order_delivered_customer_date AS TIMESTAMP) < CAST(order_purchase_timestamp AS TIMESTAMP)
        """
    ).fetchone()[0]

    delivered_before_carrier = conn.execute(
        """
        SELECT COUNT(*)
        FROM orders
        WHERE order_delivered_customer_date IS NOT NULL
          AND order_delivered_carrier_date IS NOT NULL
          AND CAST(order_delivered_customer_date AS TIMESTAMP) < CAST(order_delivered_carrier_date AS TIMESTAMP)
        """
    ).fetchone()[0]

    return {
        "approved_before_purchase": approved_before_purchase,
        "delivered_before_purchase": delivered_before_purchase,
        "delivered_before_carrier": delivered_before_carrier,
    }


def payment_reconciliation_stats(
    conn: duckdb.DuckDBPyConnection, tolerance: float = 0.05
) -> dict[str, float | int]:
    """Compare order item totals (price + freight) against sum of order payments."""
    row = conn.execute(
        """
        WITH item_totals AS (
            SELECT
                order_id,
                ROUND(SUM(price + freight_value), 2) AS expected_total
            FROM order_items
            GROUP BY order_id
        ),
        pay_totals AS (
            SELECT
                order_id,
                ROUND(SUM(payment_value), 2) AS paid_total
            FROM order_payments
            GROUP BY order_id
        )
        SELECT
            COUNT(*) AS orders_compared,
            SUM(CASE WHEN ABS(COALESCE(p.paid_total, 0) - i.expected_total) > ? THEN 1 ELSE 0 END) AS mismatched_orders,
            ROUND(COALESCE(SUM(i.expected_total), 0), 2) AS sum_expected_value,
            ROUND(COALESCE(SUM(COALESCE(p.paid_total, 0)), 0), 2) AS sum_paid_value
        FROM item_totals i
        LEFT JOIN pay_totals p ON i.order_id = p.order_id
        """,
        [tolerance],
    ).fetchone()
    return {
        "orders_compared": int(row[0]),
        "mismatched_orders": int(row[1] or 0),
        "sum_expected_value": float(row[2] or 0.0),
        "sum_paid_value": float(row[3] or 0.0),
    }


def count_untranslated_product_categories(conn: duckdb.DuckDBPyConnection) -> int:
    return conn.execute(
        """
        SELECT COUNT(DISTINCT p.product_category_name)
        FROM products p
        LEFT JOIN category_translation ct
            ON p.product_category_name = ct.product_category_name
        WHERE p.product_category_name IS NOT NULL
          AND TRIM(p.product_category_name) <> ''
          AND ct.product_category_name_english IS NULL
        """
    ).fetchone()[0]


def count_invalid_review_scores(conn: duckdb.DuckDBPyConnection) -> int:
    return conn.execute(
        """
        SELECT COUNT(*)
        FROM order_reviews
        WHERE review_score IS NULL OR review_score < 1 OR review_score > 5
        """
    ).fetchone()[0]


# ----------------------------
# UNSTRUCTURED (CFPB) CHECKS
# ----------------------------

def cfpb_basic_metrics(conn: duckdb.DuckDBPyConnection) -> dict[str, int | float]:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_records,
            SUM(CASE WHEN narrative IS NULL OR TRIM(narrative) = '' THEN 1 ELSE 0 END) AS empty_narratives,
            SUM(CASE WHEN LENGTH(TRIM(COALESCE(narrative, ''))) < 20 THEN 1 ELSE 0 END) AS short_narratives,
            ROUND(AVG(LENGTH(COALESCE(narrative, ''))), 1) AS avg_char_length,
            MAX(LENGTH(COALESCE(narrative, ''))) AS max_char_length
        FROM cfpb_complaints
        """
    ).fetchone()
    return {
        "total_records": int(row[0]),
        "empty_narratives": int(row[1] or 0),
        "short_narratives": int(row[2] or 0),
        "avg_char_length": float(row[3] or 0.0),
        "max_char_length": int(row[4] or 0),
    }


def cfpb_duplicate_metrics(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    dup_ids = conn.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT complaint_id FROM cfpb_complaints
            GROUP BY complaint_id HAVING COUNT(*) > 1
        )
        """
    ).fetchone()[0]

    dup_narratives = conn.execute(
        """
        SELECT COALESCE(SUM(cnt - 1), 0) FROM (
            SELECT sha256(LOWER(TRIM(narrative))) AS h, COUNT(*) AS cnt
            FROM cfpb_complaints
            WHERE narrative IS NOT NULL AND TRIM(narrative) <> ''
            GROUP BY h
            HAVING COUNT(*) > 1
        )
        """
    ).fetchone()[0]

    return {
        "duplicate_complaint_ids": int(dup_ids),
        "duplicate_narrative_copies": int(dup_narratives),
    }


def cfpb_encoding_and_hygiene_checks(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Detect replacement characters, control bytes, or raw HTML tags in unstructured narratives."""
    row = conn.execute(
        """
        SELECT
            SUM(CASE WHEN narrative LIKE '%' || chr(65533) || '%' THEN 1 ELSE 0 END) AS utf8_replacement_chars,
            SUM(CASE WHEN regexp_matches(COALESCE(narrative, ''), '[\\x00-\\x08\\x0B\\x0C\\x0E-\\x1F]') THEN 1 ELSE 0 END) AS control_char_records,
            SUM(CASE WHEN regexp_matches(COALESCE(narrative, ''), '<(script|div|span|br|p|html)\\b[^>]*>') THEN 1 ELSE 0 END) AS html_artifact_records
        FROM cfpb_complaints
        """
    ).fetchone()
    return {
        "utf8_replacement_chars": int(row[0] or 0),
        "control_char_records": int(row[1] or 0),
        "html_artifact_records": int(row[2] or 0),
    }


def cfpb_pii_regex_leakage_checks(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Scan unstructured narratives using DuckDB RE2 regex for unredacted PII patterns."""
    row = conn.execute(
        """
        SELECT
            SUM(CASE WHEN regexp_matches(COALESCE(narrative, ''), '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}') THEN 1 ELSE 0 END) AS email_pattern_matches,
            SUM(CASE WHEN regexp_matches(COALESCE(narrative, ''), '\\b\\d{3}-\\d{2}-\\d{4}\\b') THEN 1 ELSE 0 END) AS ssn_pattern_matches,
            SUM(CASE WHEN regexp_matches(COALESCE(narrative, ''), '\\b(?:\\(?\\d{3}\\)?[-.\\s])\\d{3}[-.\\s]\\d{4}\\b') THEN 1 ELSE 0 END) AS phone_pattern_matches,
            SUM(CASE WHEN regexp_matches(COALESCE(narrative, ''), '\\b(?:4\\d{3}|5[1-5]\\d{2}|3[47]\\d{2}|6011)[- ]?\\d{4}[- ]?\\d{4}[- ]?\\d{4}\\b') THEN 1 ELSE 0 END) AS card_pattern_matches,
            SUM(CASE WHEN regexp_matches(COALESCE(narrative, ''), 'X{2,}') THEN 1 ELSE 0 END) AS redaction_mask_records
        FROM cfpb_complaints
        """
    ).fetchone()
    return {
        "email_pattern_matches": int(row[0] or 0),
        "ssn_pattern_matches": int(row[1] or 0),
        "phone_pattern_matches": int(row[2] or 0),
        "card_pattern_matches": int(row[3] or 0),
        "redaction_mask_records": int(row[4] or 0),
    }


def cfpb_cross_field_consistency(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Validate structured metadata JSON and chronological dates alongside unstructured text."""
    row = conn.execute(
        """
        SELECT
            SUM(CASE WHEN metadata_json->>'$.product' IS NULL OR TRIM(metadata_json->>'$.product') = '' THEN 1 ELSE 0 END) AS missing_json_product,
            SUM(CASE WHEN date_received IS NOT NULL AND date_sent_to_company IS NOT NULL
                      AND TRY_CAST(SUBSTR(date_sent_to_company, 1, 10) AS DATE) < TRY_CAST(SUBSTR(date_received, 1, 10) AS DATE)
                THEN 1 ELSE 0 END) AS sent_before_received,
            SUM(CASE WHEN state IS NOT NULL AND TRIM(state) <> ''
                      AND NOT regexp_matches(state, '^[A-Z]{2}$')
                THEN 1 ELSE 0 END) AS invalid_state_codes
        FROM cfpb_complaints
        """
    ).fetchone()
    return {
        "missing_json_product": int(row[0] or 0),
        "sent_before_received": int(row[1] or 0),
        "invalid_state_codes": int(row[2] or 0),
    }


def cfpb_bm25_search_count(conn: duckdb.DuckDBPyConnection, query_terms: str) -> int:
    """Run DuckDB FTS BM25 full-text search over unstructured narratives and return matched count."""
    return int(
        conn.execute(
            """
            SELECT COUNT(*)
            FROM (
                SELECT
                    complaint_id,
                    fts_main_cfpb_complaints.match_bm25(complaint_id, ?) AS score
                FROM cfpb_complaints
            )
            WHERE score IS NOT NULL
            """,
            [query_terms],
        ).fetchone()[0]
    )


def cfpb_top_products(conn: duckdb.DuckDBPyConnection, limit: int = 8) -> list[tuple[str, int]]:
    rows = conn.execute(
        """
        SELECT COALESCE(product, 'Unknown') AS product, COUNT(*) AS cnt
        FROM cfpb_complaints
        GROUP BY 1
        ORDER BY cnt DESC
        LIMIT ?
        """,
        [limit],
    ).fetchall()
    return [(str(r[0]), int(r[1])) for r in rows]
