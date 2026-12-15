"""Orchestrates scraping → document processing → extraction → dedup → storage."""
from __future__ import annotations

import importlib
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from rapidfuzz import fuzz
from sqlalchemy import select

from config.settings import BASE_DIR, get_settings, load_json_config
from database.database_manager import get_or_create_agency, save_opportunity, session_scope
from database.models import DocumentVersion, FundingDocument, FundingOpportunity, ScraperLog
from database.schemas import FundingSchema, SourceReference
from extractors.llm_extractor import extract_funding
from extractors.pdf_extractor import extract_pdf
from processing import deadline_validator as dv
from processing.deduplication import call_year, deduplicate, normalise_title
from scrapers.base_scraper import BaseScraper, CallItem

log = logging.getLogger(__name__)
CUSTOM_SOURCES = BASE_DIR / "data" / "custom_sources.json"
AMENDMENT_RE = re.compile(r"(corrigendum|addendum|amendment|extension of (?:last|due) date|date extended|"
                          r"extended|withdrawn|cancell?ed)", re.I)


def all_sources() -> list[dict]:
    srcs = load_json_config("websites.json")["sources"]
    if CUSTOM_SOURCES.exists():
        srcs += json.loads(CUSTOM_SOURCES.read_text())
    return srcs


def add_custom_source(code: str, name: str, home_url: str, listing_urls: list[str], ministry: str = "") -> None:
    existing = json.loads(CUSTOM_SOURCES.read_text()) if CUSTOM_SOURCES.exists() else []
    existing = [s for s in existing if s["code"] != code]
    existing.append({"code": code.upper(), "name": name, "ministry": ministry, "home_url": home_url,
                     "listing_urls": listing_urls, "scraper": "scrapers.generic_scraper.GenericListingScraper",
                     "enabled": True, "verification_status": "pending"})
    CUSTOM_SOURCES.write_text(json.dumps(existing, indent=2))


def build_scraper(cfg: dict) -> BaseScraper:
    mod, cls = cfg["scraper"].rsplit(".", 1)
    return getattr(importlib.import_module(mod), cls)(cfg)


def _store_document(db, opp_id: int, url: str, title: str, content: bytes, sha: str, extracted) -> FundingDocument:
    docs_dir = Path(get_settings().documents_dir)
    path = docs_dir / f"{sha[:16]}.pdf"
    if not path.exists():
        path.write_bytes(content)
    doc = db.scalar(select(FundingDocument).where(FundingDocument.url == url, FundingDocument.opportunity_id == opp_id))
    doc_type = "corrigendum" if re.search(r"corrigend|addend|amend", title, re.I) else (
        "extension" if re.search(r"extend|extension", title, re.I) else "guidelines")
    if doc is None:
        doc = FundingDocument(opportunity_id=opp_id, url=url, title=title[:500], sha256=sha, local_path=str(path),
                              doc_type=doc_type)
        db.add(doc)
        db.flush()
    elif doc.sha256 != sha:
        doc.sha256, doc.local_path = sha, str(path)
    if not any(v.sha256 == sha for v in doc.versions):
        db.add(DocumentVersion(document_id=doc.id, sha256=sha, local_path=str(path)))
    if extracted is not None:
        doc.is_scanned, doc.page_count = extracted.is_scanned, extracted.page_count
        doc.pages, doc.tables, doc.ocr_failed = extracted.pages, extracted.tables, extracted.ocr_failed
    return doc


def process_item(scraper: BaseScraper, item: CallItem, stats: dict) -> tuple[FundingSchema, list] | None:
    item = scraper.enrich_item(item)
    texts, pages, docs = [item.date_text, item.page_text], [], []
    pdf_url, doc_title = "", None
    for t, u in item.pdf_links[:3]:
        got = scraper.download_pdf(u)
        if not got:
            continue
        content, sha = got
        tmp = Path(get_settings().documents_dir) / f"{sha[:16]}.pdf"
        tmp.write_bytes(content)
        try:
            ex = extract_pdf(str(tmp))
            stats["documents_processed"] += 1
            stats["ocr_failures"] += int(ex.ocr_failed)
            texts.append(ex.full_text)
            pages.extend(ex.pages)
        except Exception as e:
            scraper.errors.append(f"PDF extraction failed {u}: {e}")
            ex = None
        docs.append((u, t, content, sha, ex))
        pdf_url, doc_title = pdf_url or u, doc_title or t
    full = "\n".join(x for x in texts if x)
    if len(full.strip()) < 30:
        return None
    scheme = extract_funding(item.title, full, pages, scraper.agency_name, scraper.ministry, item.url,
                             pdf_url=pdf_url, application_url=item.application_url or item.url, doc_title=doc_title)
    # Dates published in the official listing table (e.g. DST Start/End Date columns)
    if item.closing_hint:
        scheme.date_conflict = bool(scheme.closing_date and scheme.closing_date != item.closing_hint)
        scheme.closes_at = getattr(item, "closes_at", None)
        scheme.is_rolling = False
        scheme.closing_date = item.closing_hint
        if scheme.application_status == "verification_required":
            scheme.application_status = "active"
        scheme.source_references.append(SourceReference(url=item.listing_url, document_title=
                                                        f"{scraper.agency_name} – official call listing",
                                                        excerpt=item.date_text[:240]))
    if item.opening_hint:
        scheme.opening_date = item.opening_hint
    if scheme.date_conflict:
        scheme.is_rolling = False
    if "fellowship" in item.title.lower() or "fellowship" in full[:120].lower():
        # Stipends and contingency allowances cannot be summed into a startup cap.
        scheme.minimum_funding_inr = scheme.maximum_funding_inr = None
    scheme.application_status = dv.classify_status(scheme)
    return scheme, docs


def _apply_amendment(db, scheme: FundingSchema) -> bool:
    """Attach a corrigendum/extension/withdrawal notice to its parent call."""
    base_title = normalise_title(AMENDMENT_RE.sub(" ", scheme.scheme_name))
    best, best_score = None, 0
    for o in db.scalars(select(FundingOpportunity).where(FundingOpportunity.funding_agency == scheme.funding_agency)):
        sc = fuzz.token_set_ratio(base_title, normalise_title(o.scheme_name))
        if sc > best_score:
            best, best_score = o, sc
    if not best or best_score < 80:
        return False
    parent = FundingSchema(**best.data)
    data = parent.model_dump()
    if dv.is_withdrawn(scheme.scheme_name + " " + scheme.scheme_description):
        data["application_status"] = "withdrawn"
    if scheme.closing_date and (not parent.closing_date or scheme.closing_date != parent.closing_date):
        data["closing_date"] = scheme.closing_date
    data["source_references"] = [r.model_dump() for r in parent.source_references] + [
        SourceReference(url=scheme.official_pdf_url or scheme.source_url,
                        document_title=f"Corrigendum/Amendment: {scheme.scheme_name}"[:300]).model_dump()]
    updated = FundingSchema(**data)
    save_opportunity(db, updated, best.agency, best.call_year, is_demo=best.is_demo)
    return True


def run_source(cfg: dict) -> dict:
    scraper = build_scraper(cfg)
    stats = {"source": cfg["code"], "calls_found": 0, "new": 0, "modified": 0, "duplicates": 0,
             "documents_processed": 0, "ocr_failures": 0, "status": "running"}
    with session_scope() as db:
        slog = ScraperLog(source_code=cfg["code"])
        db.add(slog)
        db.flush()
        log_id = slog.id
    try:
        items = scraper.discover()[: get_settings().max_pdfs_per_source]
        stats["calls_found"] = len(items)
        if not items and not scraper.errors:
            scraper.errors.append("No calls extracted. Verify source availability and page layout.")
        schemes, amendments = [], []
        for it in items:
            try:
                res = process_item(scraper, it, stats)
            except Exception as e:
                scraper.errors.append(f"{it.url}: {e}")
                continue
            if not res:
                continue
            (amendments if AMENDMENT_RE.search(it.title) else schemes).append(res)
        unique, removed = deduplicate([s for s, _ in schemes])
        stats["duplicates"] = removed
        with session_scope() as db:
            agency = get_or_create_agency(db, cfg["code"], cfg["name"], cfg.get("ministry"), cfg.get("home_url"))
            for scheme, docs in schemes:
                if scheme not in unique:
                    continue
                row, change = save_opportunity(db, scheme, agency, call_year(scheme))
                if change in ("new", "modified"):
                    stats[change] += 1
                for u, t, content, sha, ex in docs:
                    _store_document(db, row.id, u, t, content, sha, ex)
            for scheme, docs in amendments:
                if not _apply_amendment(db, scheme):
                    row, change = save_opportunity(db, scheme, agency, call_year(scheme))
                    for u, t, content, sha, ex in docs:
                        _store_document(db, row.id, u, t, content, sha, ex)
                else:
                    stats["modified"] += 1
        stats["status"] = "success" if not scraper.errors else ("partial" if items else "failed")
    except Exception as e:
        log.exception("Source %s failed", cfg["code"])
        scraper.errors.append(str(e))
        stats["status"] = "failed"
    with session_scope() as db:
        slog = db.get(ScraperLog, log_id)
        slog.finished_at = datetime.now(timezone.utc)
        slog.status = stats["status"]
        slog.pages_fetched = scraper.pages_fetched
        slog.calls_found = stats["calls_found"]
        slog.new_calls, slog.modified_calls = stats["new"], stats["modified"]
        slog.duplicates_removed = stats["duplicates"]
        slog.documents_processed, slog.ocr_failures = stats["documents_processed"], stats["ocr_failures"]
        slog.errors = scraper.errors[:100]
    stats["errors"] = scraper.errors
    return stats


def run_all(codes: list[str] | None = None) -> list[dict]:
    results = []
    for cfg in all_sources():
        if (codes and cfg["code"] not in codes) or (not codes and not cfg.get("enabled")):
            continue
        log.info("Scraping %s", cfg["code"])
        results.append(run_source(cfg))
    try:
        from intelligence.hybrid_retriever import get_retriever
        get_retriever(rebuild=True)
    except Exception as e:
        log.warning("Index rebuild failed: %s", e)
    try:
        from notifications.notification_manager import dispatch_change_alerts
        dispatch_change_alerts()
    except Exception as e:
        log.warning("Notification dispatch failed: %s", e)
    return results


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO)
    from database.database_manager import init_db
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", nargs="*", help="Source codes, e.g. DST ANRF DBT")
    a = ap.parse_args()
    init_db()
    for r in run_all(a.source):
        print(json.dumps({k: v for k, v in r.items() if k != "errors"}), f"errors={len(r['errors'])}")
