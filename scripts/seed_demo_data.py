"""Seed clearly-labelled DEMONSTRATION data through the real extraction pipeline.

Usage:  python -m scripts.seed_demo_data [--reset]
Demo records are only visible when P3_DEMO_MODE=true.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import delete

from config.settings import get_settings
from database.database_manager import get_or_create_agency, init_db, save_opportunity, session_scope
from database.models import FundingOpportunity, ScraperLog
from extractors.llm_extractor import extract_funding
from extractors.pdf_extractor import extract_pdf
from processing.deduplication import call_year, sha256_bytes
from scrapers.scraper_manager import AMENDMENT_RE, _apply_amendment, _store_document
from scripts.demo_calls import demo_calls


def make_pdf(path: Path, pages: list[str]) -> bytes:
    c = canvas.Canvas(str(path), pagesize=A4)
    for text in pages:
        y = 800
        c.setFont("Helvetica", 10)
        for para in text.split("\n"):
            words, line = para.split(), ""
            for w in words:
                if c.stringWidth(line + " " + w, "Helvetica", 10) > 500:
                    c.drawString(45, y, line.strip()); y -= 14; line = ""
                line += " " + w
            c.drawString(45, y, line.strip()); y -= 14
            if y < 60:
                c.showPage(); y = 800
        c.showPage()
    c.save()
    return path.read_bytes()


def seed(reset: bool = False, today: date | None = None) -> int:
    init_db()
    docs_dir = Path(get_settings().documents_dir) / "demo"
    docs_dir.mkdir(parents=True, exist_ok=True)
    if reset:
        with session_scope() as db:
            db.execute(delete(FundingOpportunity).where(FundingOpportunity.is_demo.is_(True)))
    n = 0
    with session_scope() as db:
        for i, call in enumerate(demo_calls(today)):
            pdf_path = docs_dir / f"demo_{i}.pdf"
            content = make_pdf(pdf_path, call["pages"])
            ex = extract_pdf(str(pdf_path))
            url = f"https://example.org/demo/{call['code'].lower()}/{i}.pdf"
            scheme = extract_funding(call["title"], ex.full_text, ex.pages, call["agency"], "Demonstration",
                                     source_url=f"https://example.org/demo/{call['code'].lower()}",
                                     pdf_url=url, application_url="https://example.org/demo/apply",
                                     doc_title=call["title"])
            scheme.is_demo = True
            agency = get_or_create_agency(db, call["code"], call["agency"], "Demonstration")
            if call.get("amendment") or AMENDMENT_RE.search(call["title"]):
                db.flush()
                if _apply_amendment(db, scheme):
                    continue
            row, _ = save_opportunity(db, scheme, agency, call_year(scheme), is_demo=True)
            _store_document(db, row.id, url, call["title"], content, sha256_bytes(content), ex)
            n += 1
        db.add(ScraperLog(source_code="DEMO", status="success", finished_at=datetime.now(timezone.utc),
                          calls_found=n, new_calls=n, errors=["Demonstration data – not from live sources"]))
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    print(f"Seeded {seed(ap.parse_args().reset)} demonstration records (is_demo=True).")
