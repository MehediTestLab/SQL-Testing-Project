"""Pytest fixtures for serverless DuckDB structured (Olist) and unstructured (CFPB) QA."""

from __future__ import annotations

from pathlib import Path
import pytest

from src.db import (
    connect_serverless,
    has_real_cfpb_data,
    has_real_olist_data,
    load_cfpb_from_jsonl,
    load_olist_from_csv_dir,
)
from src.synthetic_data import load_synthetic_cfpb, load_synthetic_olist


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OLIST_DIR = PROJECT_ROOT / "data" / "olist"
CFPB_FILE = PROJECT_ROOT / "data" / "cfpb" / "cfpb_complaints.jsonl"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--data-mode",
        action="store",
        default="auto",
        choices=("auto", "real", "synthetic"),
        help="Dataset mode: auto (use local real data if available, else synthetic), real, or synthetic.",
    )


@pytest.fixture(scope="session")
def data_mode(request: pytest.FixtureRequest) -> str:
    return str(request.config.getoption("--data-mode"))


@pytest.fixture(scope="session")
def olist_context(data_mode: str):
    """Session-scoped serverless DuckDB connection loaded with Olist 9-table schema."""
    conn = connect_serverless(":memory:")
    use_real = data_mode == "real" or (data_mode == "auto" and has_real_olist_data(OLIST_DIR))

    if use_real:
        if not has_real_olist_data(OLIST_DIR):
            pytest.skip(f"Real Olist CSVs not found in {OLIST_DIR}")
        counts = load_olist_from_csv_dir(conn, OLIST_DIR)
        source = "real"
    else:
        counts = load_synthetic_olist(conn)
        source = "synthetic"

    yield {"conn": conn, "counts": counts, "source": source}
    conn.close()


@pytest.fixture(scope="session")
def cfpb_context(data_mode: str):
    """Session-scoped serverless DuckDB connection loaded with CFPB unstructured narratives + BM25 FTS."""
    conn = connect_serverless(":memory:")
    use_real = data_mode == "real" or (data_mode == "auto" and has_real_cfpb_data(CFPB_FILE))

    if use_real:
        if not has_real_cfpb_data(CFPB_FILE):
            pytest.skip(f"Real CFPB JSONL not found at {CFPB_FILE}")
        total = load_cfpb_from_jsonl(conn, CFPB_FILE, build_fts_index=True)
        source = "real"
    else:
        total = load_synthetic_cfpb(conn, build_fts_index=True)
        source = "synthetic"

    yield {"conn": conn, "total": total, "source": source}
    conn.close()
