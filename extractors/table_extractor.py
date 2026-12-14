"""Table extraction with pdfplumber, preserving page numbers."""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def extract_tables(pdf_path: str, max_pages: int = 80) -> list[dict]:
    import pdfplumber
    tables: list[dict] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages[:max_pages], start=1):
                for t in page.extract_tables() or []:
                    rows = [[(c or "").strip() for c in row] for row in t if row and any(row)]
                    if len(rows) >= 2:
                        tables.append({"page": i, "rows": rows})
    except Exception as e:
        log.warning("Table extraction failed for %s: %s", pdf_path, e)
    return tables


def tables_to_text(tables: list[dict]) -> str:
    out = []
    for t in tables:
        out.append(f"[Table, page {t['page']}]")
        out.extend(" | ".join(r) for r in t["rows"])
    return "\n".join(out)
