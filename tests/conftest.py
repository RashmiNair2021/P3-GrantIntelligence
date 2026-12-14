"""Isolated test database with demo data seeded through the real pipeline."""
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp(prefix="p3test_")
os.environ.update({"P3_DATABASE_URL": f"sqlite:///{_tmp}/test.db", "P3_DEMO_MODE": "true",
                   "P3_DOCUMENTS_DIR": f"{_tmp}/docs", "P3_LLM_ENABLED": "false", "P3_REQUEST_DELAY_SECONDS": "0",
                   "P3_SECRET_KEY": "test", "P3_ADMIN_PASSWORD": "AdminPass123", "P3_MAX_RETRIES": "1"})

TODAY = date(2026, 12, 14)


@pytest.fixture(scope="session")
def seeded():
    from scripts.seed_demo_data import seed
    from intelligence.hybrid_retriever import get_retriever
    n = seed(reset=True, today=TODAY)
    get_retriever(rebuild=True)
    return n


@pytest.fixture
def today():
    return TODAY
