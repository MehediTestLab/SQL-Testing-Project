"""Automated serverless SQL QA tests for structured 9-table Olist e-commerce schema."""

from __future__ import annotations

import pytest

from src.db import connect_serverless
from src.synthetic_data import load_synthetic_olist
from src.validators import (
    count_duplicate_pks,
    count_invalid_review_scores,
    count_negative_or_zero_prices,
    count_orphan_fk,
    count_timestamp_anomalies,
    count_untranslated_product_categories,
    olist_table_counts,
    payment_reconciliation_stats,
)


pytestmark = pytest.mark.structured


def test_all_nine_tables_loaded_and_non_empty(olist_context):
    counts = olist_table_counts(olist_context["conn"])
    assert len(counts) == 9
    for table, count in counts.items():
        assert count > 0, f"Table {table} is empty"


@pytest.mark.parametrize(
    "table,pk_cols",
    [
        ("customers", ["customer_id"]),
        ("orders", ["order_id"]),
        ("order_items", ["order_id", "order_item_id"]),
        ("order_payments", ["order_id", "payment_sequential"]),
        ("products", ["product_id"]),
        ("sellers", ["seller_id"]),
        ("category_translation", ["product_category_name"]),
    ],
)
def test_primary_key_uniqueness(olist_context, table: str, pk_cols: list[str]):
    dups = count_duplicate_pks(olist_context["conn"], table, pk_cols)
    assert dups == 0, f"Found {dups} duplicate primary keys in {table} ({pk_cols})"


@pytest.mark.parametrize(
    "child_table,child_col,parent_table,parent_col",
    [
        ("orders", "customer_id", "customers", "customer_id"),
        ("order_items", "order_id", "orders", "order_id"),
        ("order_items", "product_id", "products", "product_id"),
        ("order_items", "seller_id", "sellers", "seller_id"),
        ("order_payments", "order_id", "orders", "order_id"),
        ("order_reviews", "order_id", "orders", "order_id"),
    ],
)
def test_foreign_key_referential_integrity(
    olist_context, child_table: str, child_col: str, parent_table: str, parent_col: str
):
    orphans = count_orphan_fk(
        olist_context["conn"], child_table, child_col, parent_table, parent_col
    )
    assert orphans == 0, (
        f"Found {orphans} orphan FK records: {child_table}.{child_col} -> {parent_table}.{parent_col}"
    )


def test_price_and_freight_non_negative(olist_context):
    invalid = count_negative_or_zero_prices(olist_context["conn"])
    assert invalid == 0, f"Found {invalid} order_items with price <= 0 or freight_value < 0"


def test_review_score_domain_1_to_5(olist_context):
    invalid = count_invalid_review_scores(olist_context["conn"])
    assert invalid == 0, f"Found {invalid} reviews outside valid 1..5 score domain"


def test_order_lifecycle_timestamp_chronology(olist_context):
    anomalies = count_timestamp_anomalies(olist_context["conn"])
    assert anomalies["approved_before_purchase"] == 0
    assert anomalies["delivered_before_purchase"] == 0
    if olist_context["source"] == "synthetic":
        assert anomalies["delivered_before_carrier"] == 0
    else:
        # Real Olist contains documented carrier-vs-customer timestamp quirks; enforce strict upper audit threshold (<0.1%)
        total_orders = olist_context["counts"]["orders"]
        assert anomalies["delivered_before_carrier"] / total_orders < 0.001


def test_payment_to_order_item_reconciliation(olist_context):
    stats = payment_reconciliation_stats(olist_context["conn"], tolerance=0.05)
    assert stats["orders_compared"] > 0
    if olist_context["source"] == "synthetic":
        assert stats["mismatched_orders"] == 0
        assert stats["sum_paid_value"] == stats["sum_expected_value"]
    else:
        # In real Olist data, verify >99% order reconciliation rate and log exact discrepancies in audit report
        mismatch_rate = stats["mismatched_orders"] / stats["orders_compared"]
        assert mismatch_rate < 0.01, f"Payment reconciliation mismatch rate too high: {mismatch_rate:.4%}"


def test_product_category_translation_coverage(olist_context):
    untranslated = count_untranslated_product_categories(olist_context["conn"])
    if olist_context["source"] == "synthetic":
        assert untranslated == 0
    else:
        # Real Olist is known to have 2 untranslated Portuguese categories (pc_gamer, portateis_cozinha...)
        assert untranslated <= 5, f"Unexpectedly high untranslated categories: {untranslated}"


def test_negative_validator_catches_injected_structured_defects():
    """Negative QA proof: inject PK dup, orphan FK, negative price, and bad timestamp to prove detectors fire."""
    conn = connect_serverless(":memory:")
    try:
        load_synthetic_olist(conn)
        conn.execute(
            """
            INSERT INTO orders VALUES (
                'ord_1', 'ghost_customer', 'delivered',
                '2024-04-10 10:00:00', '2024-04-09 10:00:00',
                '2024-04-11 10:00:00', '2024-04-08 10:00:00', '2024-04-20 00:00:00'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO order_items VALUES (
                'ord_999', 1, 'prod_1', 'sell_1', '2024-04-14 10:00:00', -25.00, -1.00
            )
            """
        )

        assert count_duplicate_pks(conn, "orders", ["order_id"]) == 1
        assert count_orphan_fk(conn, "orders", "customer_id", "customers", "customer_id") == 1
        assert count_orphan_fk(conn, "order_items", "order_id", "orders", "order_id") == 1
        assert count_negative_or_zero_prices(conn) == 1
        ts = count_timestamp_anomalies(conn)
        assert ts["approved_before_purchase"] == 1
        assert ts["delivered_before_purchase"] == 1
    finally:
        conn.close()
