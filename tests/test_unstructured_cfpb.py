"""Automated serverless SQL, RE2 regex, JSON & BM25 FTS QA tests for unstructured CFPB narratives."""

from __future__ import annotations

import pytest

from src.db import connect_serverless
from src.synthetic_data import load_synthetic_cfpb
from src.validators import (
    cfpb_basic_metrics,
    cfpb_bm25_search_count,
    cfpb_cross_field_consistency,
    cfpb_duplicate_metrics,
    cfpb_encoding_and_hygiene_checks,
    cfpb_pii_regex_leakage_checks,
)


pytestmark = pytest.mark.unstructured


def test_cfpb_narratives_loaded_and_non_empty(cfpb_context):
    metrics = cfpb_basic_metrics(cfpb_context["conn"])
    assert metrics["total_records"] > 0
    assert metrics["empty_narratives"] == 0, f"Found {metrics['empty_narratives']} empty narratives"
    assert metrics["avg_char_length"] >= 50.0


def test_cfpb_complaint_id_uniqueness_and_duplicate_hash_audit(cfpb_context):
    dups = cfpb_duplicate_metrics(cfpb_context["conn"])
    assert dups["duplicate_complaint_ids"] == 0
    if cfpb_context["source"] == "synthetic":
        assert dups["duplicate_narrative_copies"] == 0
    else:
        # Audit bound on real consumer submissions (consumers sometimes re-submit identical complaint text)
        dup_ratio = dups["duplicate_narrative_copies"] / cfpb_context["total"]
        assert dup_ratio < 0.25, f"Unusually high duplicate narrative ratio: {dup_ratio:.2%}"


def test_cfpb_utf8_encoding_and_text_hygiene(cfpb_context):
    hygiene = cfpb_encoding_and_hygiene_checks(cfpb_context["conn"])
    assert hygiene["utf8_replacement_chars"] == 0, "Found UTF-8 replacement characters (U+FFFD)"
    assert hygiene["control_char_records"] == 0, "Found unstripped binary control characters"
    assert hygiene["html_artifact_records"] == 0, "Found raw HTML tags inside plain-text narratives"


def test_cfpb_pii_regex_leakage_detection(cfpb_context):
    pii = cfpb_pii_regex_leakage_checks(cfpb_context["conn"])
    assert pii["ssn_pattern_matches"] == 0, f"Detected {pii['ssn_pattern_matches']} unredacted SSN patterns"
    assert pii["card_pattern_matches"] == 0, f"Detected {pii['card_pattern_matches']} unredacted card patterns"
    # Verify CFPB redaction mask (XXXX) is actively present in the dataset
    assert pii["redaction_mask_records"] > 0
    if cfpb_context["source"] == "synthetic":
        assert pii["email_pattern_matches"] == 0
        assert pii["phone_pattern_matches"] == 0


def test_cfpb_json_metadata_and_date_consistency(cfpb_context):
    checks = cfpb_cross_field_consistency(cfpb_context["conn"])
    assert checks["missing_json_product"] == 0
    if cfpb_context["source"] == "synthetic":
        assert checks["sent_before_received"] == 0
        assert checks["invalid_state_codes"] == 0
    else:
        # Allow tiny real-world metadata edge-case tolerance while documenting exact counts in HTML report
        assert checks["sent_before_received"] / cfpb_context["total"] < 0.01


def test_cfpb_bm25_full_text_search_relevance(cfpb_context):
    conn = cfpb_context["conn"]
    credit_hits = cfpb_bm25_search_count(conn, "credit report")
    payment_hits = cfpb_bm25_search_count(conn, "payment")
    gibberish_hits = cfpb_bm25_search_count(conn, "zxqvbnmjqwkplm")

    assert credit_hits > 0, "BM25 FTS returned 0 results for 'credit report'"
    assert payment_hits > 0, "BM25 FTS returned 0 results for 'payment'"
    assert gibberish_hits == 0, "BM25 FTS returned false positive for nonexistent token"


def test_negative_validator_catches_injected_unstructured_pii_and_hygiene_defects():
    """Negative QA proof: inject SSN, email, credit card, phone, HTML tag, and bad UTF-8 to prove RE2 checks fire."""
    conn = connect_serverless(":memory:")
    try:
        load_synthetic_cfpb(conn, build_fts_index=False)
        conn.execute(
            """
            INSERT INTO cfpb_complaints VALUES (
                'SYN-BAD-1',
                '2025-03-10',
                '2025-03-08',
                'Credit card',
                'General-purpose',
                'Leakage test',
                'TEST CORP',
                'INVALID_ST',
                'Web',
                'Yes',
                'Contact jane.doe@example.com or 240-555-0199 SSN 123-45-6789 card 4111-2222-3333-4444 <script>alert(1)</script> ' || chr(65533),
                to_json({'product': 'Credit card'})
            )
            """
        )

        pii = cfpb_pii_regex_leakage_checks(conn)
        hygiene = cfpb_encoding_and_hygiene_checks(conn)
        cross = cfpb_cross_field_consistency(conn)

        assert pii["email_pattern_matches"] == 1
        assert pii["phone_pattern_matches"] == 1
        assert pii["ssn_pattern_matches"] == 1
        assert pii["card_pattern_matches"] == 1
        assert hygiene["utf8_replacement_chars"] == 1
        assert hygiene["html_artifact_records"] == 1
        assert cross["sent_before_received"] == 1
        assert cross["invalid_state_codes"] == 1
    finally:
        conn.close()
