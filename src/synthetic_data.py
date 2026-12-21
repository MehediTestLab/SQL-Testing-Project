"""Synthetic in-memory fixtures for GitHub Actions CI without committing raw public data."""

from __future__ import annotations

import duckdb
import pandas as pd


def load_synthetic_olist(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Create a clean 9-table synthetic Olist schema directly inside DuckDB."""
    tables: dict[str, pd.DataFrame] = {
        "customers": pd.DataFrame(
            [
                {"customer_id": "cust_1", "customer_unique_id": "uniq_1", "customer_zip_code_prefix": 10001, "customer_city": "sao paulo", "customer_state": "SP"},
                {"customer_id": "cust_2", "customer_unique_id": "uniq_2", "customer_zip_code_prefix": 20002, "customer_city": "rio de janeiro", "customer_state": "RJ"},
                {"customer_id": "cust_3", "customer_unique_id": "uniq_1", "customer_zip_code_prefix": 10001, "customer_city": "sao paulo", "customer_state": "SP"},
            ]
        ),
        "orders": pd.DataFrame(
            [
                {
                    "order_id": "ord_1",
                    "customer_id": "cust_1",
                    "order_status": "delivered",
                    "order_purchase_timestamp": "2024-01-10 10:00:00",
                    "order_approved_at": "2024-01-10 10:15:00",
                    "order_delivered_carrier_date": "2024-01-11 12:00:00",
                    "order_delivered_customer_date": "2024-01-15 16:30:00",
                    "order_estimated_delivery_date": "2024-01-20 00:00:00",
                },
                {
                    "order_id": "ord_2",
                    "customer_id": "cust_2",
                    "order_status": "delivered",
                    "order_purchase_timestamp": "2024-02-05 14:00:00",
                    "order_approved_at": "2024-02-05 14:20:00",
                    "order_delivered_carrier_date": "2024-02-06 09:00:00",
                    "order_delivered_customer_date": "2024-02-10 11:00:00",
                    "order_estimated_delivery_date": "2024-02-14 00:00:00",
                },
                {
                    "order_id": "ord_3",
                    "customer_id": "cust_3",
                    "order_status": "shipped",
                    "order_purchase_timestamp": "2024-03-01 09:00:00",
                    "order_approved_at": "2024-03-01 09:05:00",
                    "order_delivered_carrier_date": "2024-03-02 15:00:00",
                    "order_delivered_customer_date": None,
                    "order_estimated_delivery_date": "2024-03-10 00:00:00",
                },
            ]
        ),
        "order_items": pd.DataFrame(
            [
                {"order_id": "ord_1", "order_item_id": 1, "product_id": "prod_1", "seller_id": "sell_1", "shipping_limit_date": "2024-01-14 10:00:00", "price": 100.00, "freight_value": 15.50},
                {"order_id": "ord_1", "order_item_id": 2, "product_id": "prod_2", "seller_id": "sell_2", "shipping_limit_date": "2024-01-14 10:00:00", "price": 50.00, "freight_value": 10.00},
                {"order_id": "ord_2", "order_item_id": 1, "product_id": "prod_2", "seller_id": "sell_2", "shipping_limit_date": "2024-02-09 14:00:00", "price": 75.00, "freight_value": 12.25},
                {"order_id": "ord_3", "order_item_id": 1, "product_id": "prod_1", "seller_id": "sell_1", "shipping_limit_date": "2024-03-05 09:00:00", "price": 120.00, "freight_value": 20.00},
            ]
        ),
        "order_payments": pd.DataFrame(
            [
                {"order_id": "ord_1", "payment_sequential": 1, "payment_type": "credit_card", "payment_installments": 2, "payment_value": 175.50},
                {"order_id": "ord_2", "payment_sequential": 1, "payment_type": "boleto", "payment_installments": 1, "payment_value": 87.25},
                {"order_id": "ord_3", "payment_sequential": 1, "payment_type": "credit_card", "payment_installments": 3, "payment_value": 140.00},
            ]
        ),
        "order_reviews": pd.DataFrame(
            [
                {"review_id": "rev_1", "order_id": "ord_1", "review_score": 5, "review_comment_title": "Great", "review_comment_message": "Fast shipping", "review_creation_date": "2024-01-16 00:00:00", "review_answer_timestamp": "2024-01-16 12:00:00"},
                {"review_id": "rev_2", "order_id": "ord_2", "review_score": 4, "review_comment_title": "Good", "review_comment_message": "Item as described", "review_creation_date": "2024-02-11 00:00:00", "review_answer_timestamp": "2024-02-11 18:00:00"},
            ]
        ),
        "products": pd.DataFrame(
            [
                {"product_id": "prod_1", "product_category_name": "informatica_acessorios", "product_name_lenght": 40, "product_description_lenght": 250, "product_photos_qty": 2, "product_weight_g": 450, "product_length_cm": 20, "product_height_cm": 10, "product_width_cm": 15},
                {"product_id": "prod_2", "product_category_name": "beleza_saude", "product_name_lenght": 35, "product_description_lenght": 180, "product_photos_qty": 1, "product_weight_g": 200, "product_length_cm": 12, "product_height_cm": 8, "product_width_cm": 10},
            ]
        ),
        "sellers": pd.DataFrame(
            [
                {"seller_id": "sell_1", "seller_zip_code_prefix": 10001, "seller_city": "sao paulo", "seller_state": "SP"},
                {"seller_id": "sell_2", "seller_zip_code_prefix": 20002, "seller_city": "rio de janeiro", "seller_state": "RJ"},
            ]
        ),
        "geolocation": pd.DataFrame(
            [
                {"geolocation_zip_code_prefix": 10001, "geolocation_lat": -23.5505, "geolocation_lng": -46.6333, "geolocation_city": "sao paulo", "geolocation_state": "SP"},
                {"geolocation_zip_code_prefix": 20002, "geolocation_lat": -22.9068, "geolocation_lng": -43.1729, "geolocation_city": "rio de janeiro", "geolocation_state": "RJ"},
            ]
        ),
        "category_translation": pd.DataFrame(
            [
                {"product_category_name": "informatica_acessorios", "product_category_name_english": "computers_accessories"},
                {"product_category_name": "beleza_saude", "product_category_name_english": "health_beauty"},
            ]
        ),
    }

    counts: dict[str, int] = {}
    for name, df in tables.items():
        conn.register(f"_tmp_{name}", df)
        conn.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _tmp_{name}")
        conn.unregister(f"_tmp_{name}")
        counts[name] = len(df)
    return counts


def load_synthetic_cfpb(
    conn: duckdb.DuckDBPyConnection, build_fts_index: bool = True
) -> int:
    """Create a synthetic unstructured CFPB complaints table inside DuckDB."""
    records = pd.DataFrame(
        [
            {
                "complaint_id": "SYN-1001",
                "date_received": "2025-01-12",
                "date_sent_to_company": "2025-01-13",
                "product": "Credit reporting or other personal consumer reports",
                "sub_product": "Credit reporting",
                "issue": "Incorrect information on your report",
                "company": "SYNTHETIC BUREAU INC",
                "state": "MD",
                "submitted_via": "Web",
                "timely": "Yes",
                "narrative": "I noticed an inaccurate credit report error showing a late payment on account XXXX from XX/XX/2024 that was already paid in full.",
            },
            {
                "complaint_id": "SYN-1002",
                "date_received": "2025-01-15",
                "date_sent_to_company": "2025-01-15",
                "product": "Credit card",
                "sub_product": "General-purpose credit card or charge card",
                "issue": "Problem with a purchase shown on your statement",
                "company": "SYNTHETIC BANK NA",
                "state": "VA",
                "submitted_via": "Web",
                "timely": "Yes",
                "narrative": "An unauthorized charge appeared on my billing statement for XXXX dollars and customer support refused to open a billing dispute.",
            },
            {
                "complaint_id": "SYN-1003",
                "date_received": "2025-02-01",
                "date_sent_to_company": "2025-02-02",
                "product": "Debt collection",
                "sub_product": "I do not know",
                "issue": "Attempts to collect debt not owed",
                "company": "SYNTHETIC RECOVERY LLC",
                "state": "TX",
                "submitted_via": "Web",
                "timely": "Yes",
                "narrative": "A collector keeps contacting me about an unknown medical debt XXXX without providing written debt validation as requested.",
            },
            {
                "complaint_id": "SYN-1004",
                "date_received": "2025-02-10",
                "date_sent_to_company": "2025-02-11",
                "product": "Mortgage",
                "sub_product": "Conventional home mortgage",
                "issue": "Trouble during payment process",
                "company": "SYNTHETIC MORTGAGE CORP",
                "state": "CA",
                "submitted_via": "Web",
                "timely": "Yes",
                "narrative": "My monthly mortgage escrow payment was misapplied by the servicer, causing an incorrect late fee on account XXXX.",
            },
        ]
    )
    conn.register("_tmp_cfpb", records)
    conn.execute(
        """
        CREATE OR REPLACE TABLE cfpb_complaints AS
        SELECT
            complaint_id,
            date_received,
            date_sent_to_company,
            product,
            sub_product,
            issue,
            company,
            state,
            submitted_via,
            timely,
            narrative,
            to_json(
                {
                    'product': product,
                    'issue': issue,
                    'state': state,
                    'submitted_via': submitted_via,
                    'timely': timely
                }
            ) AS metadata_json
        FROM _tmp_cfpb
        """
    )
    conn.unregister("_tmp_cfpb")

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
    return len(records)
