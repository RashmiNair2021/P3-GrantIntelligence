"""Scraper, PDF and OCR tests using local fixtures (no network)."""
from pathlib import Path

import requests
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from extractors.pdf_extractor import extract_pdf, has_text_layer
from scrapers.anrf_scraper import ANRFScraper
from scrapers.base_scraper import BaseScraper
from scrapers.dbt_scraper import DBTScraper
from scrapers.dst_scraper import DSTScraper

FIX = Path(__file__).parent / "fixtures"


class FakeResp:
    def __init__(self, url, body: bytes, status=200, ctype="text/html"):
        self.url, self.content, self.status_code = url, body, status
        self.headers = {"Content-Type": ctype}

    @property
    def text(self):
        return self.content.decode("utf-8", "ignore")

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeSession(requests.Session):
    def __init__(self, routes):
        super().__init__()
        self.routes, self.calls = routes, []

    def get(self, url, **kw):
        self.calls.append(url)
        if url in self.routes:
            body, status = self.routes[url]
            return FakeResp(url, body, status, "application/pdf" if url.endswith(".pdf") else "text/html")
        return FakeResp(url, b"", 404)


def _pdf(path: Path, text: str) -> bytes:
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for line in text.split("\n"):
        c.drawString(40, y, line)
        y -= 14
    c.showPage()
    c.save()
    return path.read_bytes()


def test_dst_listing_and_robots(tmp_path):
    pdf = _pdf(tmp_path / "c.pdf", "Call for proposals. Startups and companies eligible.\nGrant up to Rs. 40 lakh.")
    routes = {
        "https://dst.gov.in/robots.txt": (b"User-agent: *\nDisallow: /private/\n", 200),
        "https://dst.gov.in/call-for-proposals": ((FIX / "dst_listing.html").read_bytes(), 200),
        "https://dst.gov.in/sites/default/files/cfp_supra_2026.pdf": (pdf, 200),
    }
    sc = DSTScraper({"listing_urls":["https://dst.gov.in/call-for-proposals"]}, session=FakeSession(routes))
    items = sc.discover()
    titles = [i.title for i in items]
    assert any("SUPRA" in t for t in titles)
    assert not sc.allowed("https://dst.gov.in/private/x")
    supra = next(i for i in items if "SUPRA" in i.title)
    assert supra.pdf_links and sc.download_pdf(supra.pdf_links[0][1])
    from datetime import date
    assert supra.opening_hint == date(2026, 12, 1) and supra.closing_hint == date(2027, 1, 31)
    # full processing: listing End Date becomes the verified deadline with a source reference
    from scrapers.scraper_manager import process_item
    stats = {"documents_processed": 0, "ocr_failures": 0}
    scheme, docs = process_item(sc, supra, stats)
    assert scheme.closing_date == date(2027, 1, 31) and stats["documents_processed"] == 1
    assert any("call listing" in (r.document_title or "") for r in scheme.source_references)


def test_login_and_captcha_pages_not_bypassed():
    routes = {"https://x.gov.in/robots.txt": (b"", 404),
              "https://x.gov.in/calls": (b"<html><form>Please log in. captcha</form></html>", 200),
              "https://x.gov.in/secure": (b"", 403)}
    sc = BaseScraper({"code": "X", "home_url": "https://x.gov.in/", "listing_urls": ["https://x.gov.in/calls"]},
                     session=FakeSession(routes))
    assert sc.fetch("https://x.gov.in/calls") is None
    assert sc.fetch("https://x.gov.in/secure") is None
    assert any("CAPTCHA" in e or "Access restricted" in e for e in sc.errors)


def test_anrf_and_dbt_parsers():
    from bs4 import BeautifulSoup
    a = ANRFScraper(session=FakeSession({}))
    items = a.parse_listing(BeautifulSoup((FIX / "anrf_home.html").read_text(), "lxml"), "https://anrf.gov.in/")
    assert any("MATRICS" in i.title for i in items) and not a.default_academic_only  # Agency alone cannot determine eligibility
    from datetime import date
    pm = next(i for i in items if "Early Career" in i.title)  # announcement without a link
    assert pm.closing_hint == date(2027, 1, 15) and "anrfonline" in pm.application_url
    d = DBTScraper(session=FakeSession({}))
    items = d.parse_listing(BeautifulSoup((FIX / "dbt_listing.html").read_text(), "lxml"),
                            "https://dbtindia.gov.in/latest-announcement")
    titles = [i.title for i in items]
    assert "Call for Proposals in Animal Biotechnology 2026" in titles  # title taken from row, link says "Details"
    assert any("Corrigendum" in t for t in titles)
    assert not any("Advertisement" in t for t in titles)
    assert all("login" not in i.url for i in items)


def test_digital_pdf_extraction_pages_and_tables(tmp_path):
    p = tmp_path / "d.pdf"
    _pdf(p, "Eligibility\nStartups must be DPIIT recognised.\nFinancial Support\nUp to Rs. 25 lakh.")
    ex = extract_pdf(str(p))
    assert has_text_layer(str(p)) and not ex.is_scanned
    assert ex.pages[0]["page"] == 1 and "DPIIT" in ex.full_text
    assert "Eligibility" in ex.sections()


def test_scanned_pdf_ocr(tmp_path):
    import fitz
    import numpy as np
    import cv2
    img = np.full((900, 1300, 3), 255, np.uint8)
    cv2.putText(img, "LAST DATE 31-01-2027", (60, 300), cv2.FONT_HERSHEY_SIMPLEX, 2.2, (0, 0, 0), 5)
    cv2.putText(img, "GRANT UPTO RS 50 LAKH", (60, 500), cv2.FONT_HERSHEY_SIMPLEX, 2.2, (0, 0, 0), 5)
    png = tmp_path / "s.png"
    cv2.imwrite(str(png), img)
    doc = fitz.open()
    page = doc.new_page(width=650, height=450)
    page.insert_image(page.rect, filename=str(png))
    doc.save(tmp_path / "s.pdf")
    ex = extract_pdf(str(tmp_path / "s.pdf"))
    assert ex.is_scanned and ex.pages[0]["method"] == "ocr"
    assert "2027" in ex.full_text and "LAKH" in ex.full_text.upper()
