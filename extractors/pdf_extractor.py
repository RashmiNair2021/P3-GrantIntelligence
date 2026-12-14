"""Digital/scanned PDF text extraction with page numbers and section detection."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from extractors.ocr_extractor import ocr_pdf_page
from extractors.table_extractor import extract_tables

log = logging.getLogger(__name__)
MIN_CHARS_PER_PAGE = 40
HEADING_KEYWORDS = re.compile(
    r"^(\d+(\.\d+)*\.?\s+)?(eligibility|who can apply|exclusion|not eligible|funding|financial (support|assistance)|"
    r"budget|duration|how to apply|application procedure|submission|important dates|timeline|deadline|"
    r"documents? required|objectives?|scope|background|introduction|selection|evaluation)\b", re.I)


@dataclass
class ExtractedPDF:
    path: str
    page_count: int
    is_scanned: bool
    pages: list[dict] = field(default_factory=list)  # {"page", "text", "method", "confidence"}
    tables: list[dict] = field(default_factory=list)
    headings: list[dict] = field(default_factory=list)
    ocr_failed: bool = False

    @property
    def full_text(self) -> str:
        return "\n".join(f"[page {p['page']}]\n{p['text']}" for p in self.pages)

    def sections(self) -> dict[str, list[dict]]:
        """Group text by detected heading -> list of {page, text}."""
        out: dict[str, list[dict]] = {}
        current = "General"
        for p in self.pages:
            for line in p["text"].splitlines():
                s = line.strip()
                if 3 <= len(s) <= 90 and HEADING_KEYWORDS.match(s):
                    current = s.rstrip(":")
                    continue
                if s:
                    out.setdefault(current, []).append({"page": p["page"], "text": s})
        return out


def has_text_layer(path: str, sample_pages: int = 3) -> bool:
    import fitz
    with fitz.open(path) as doc:
        n = min(sample_pages, doc.page_count)
        return n > 0 and sum(len(doc[i].get_text("text").strip()) for i in range(n)) >= MIN_CHARS_PER_PAGE * n


def extract_pdf(path: str, max_pages: int = 80, do_ocr: bool = True) -> ExtractedPDF:
    import fitz
    with fitz.open(path) as doc:
        n = doc.page_count
        scanned_pages = 0
        result = ExtractedPDF(path=path, page_count=n, is_scanned=False)
        for i in range(min(n, max_pages)):
            page = doc[i]
            text = page.get_text("text")
            method, conf = "text", 1.0
            if len(text.strip()) < MIN_CHARS_PER_PAGE:
                scanned_pages += 1
                if do_ocr:
                    try:
                        text, conf = ocr_pdf_page(page)
                        method = "ocr"
                    except Exception as e:
                        log.warning("OCR failed on %s p%d: %s", path, i + 1, e)
                        result.ocr_failed = True
                        method, conf = "ocr_failed", 0.0
            result.pages.append({"page": i + 1, "text": text, "method": method, "confidence": round(conf, 3)})
            # headings by font size
            try:
                for b in page.get_text("dict")["blocks"]:
                    for l in b.get("lines", []):
                        spans = l.get("spans", [])
                        if not spans:
                            continue
                        t = "".join(s["text"] for s in spans).strip()
                        size = max(s["size"] for s in spans)
                        bold = any("Bold" in s.get("font", "") for s in spans)
                        if 3 <= len(t) <= 100 and (size >= 12.5 or bold):
                            result.headings.append({"page": i + 1, "text": t, "size": round(size, 1)})
            except Exception:
                pass
        result.is_scanned = scanned_pages > 0 and scanned_pages >= max(1, min(n, max_pages) // 2)
    if not result.is_scanned:
        result.tables = extract_tables(path, max_pages=max_pages)
    return result


def find_page(extracted: ExtractedPDF, needle: str) -> int | None:
    """Locate the page on which a phrase appears (for source citations)."""
    nl = needle.lower()[:60]
    for p in extracted.pages:
        if nl and nl in p["text"].lower():
            return p["page"]
    return None
