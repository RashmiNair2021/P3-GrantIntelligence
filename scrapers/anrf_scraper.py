"""ANRF – Anusandhan National Research Foundation scraper.

Verified structure (Dec 2026): anrf.gov.in is a JavaScript-rendered site. The
"Funding Opportunities" tabs (All / Active / Upcoming / Archive) load
dynamically, while the home page also carries plain-text announcements such as
"... call for proposals is open until 02-December-2026, 5 PM" without a link,
and PDF notices under /assets/pdf/. Proposals are submitted on
https://www.anrfonline.in/ANRF/HomePage. Set P3_USE_PLAYWRIGHT=true on a
server with Chromium to read the dynamic tabs.

ANRF grants are generally for researchers at academic/R&D institutions, so
calls are flagged academic-only unless the guidelines admit startups/industry.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from processing.deadline_validator import extract_deadline
from scrapers.base_scraper import CALL_KEYWORDS, BaseScraper, CallItem

ANRF_PROGRAMME = re.compile(r"(\bCRG\b|\bSRG\b|\bMATRICS\b|\bEMEQ\b|\bPAIR\b|\bMAHA\b|\bARG\b|"
                            r"\bIRG\b|fellowship|\bPMECRG\b|early career research grant|research grant|call)", re.I)
ANNOUNCE = re.compile(r"(call for (?:proposals?|applications?)|invit\w+ (?:proposals?|applications?)|"
                      r"expression of interest|\bEOI\b|applications? (?:are )?(?:open|invited))", re.I)


class ANRFScraper(BaseScraper):
    code = "ANRF"
    agency_name = "Anusandhan National Research Foundation"
    ministry = "Department of Science and Technology"
    home_url = "https://anrf.gov.in/"
    listing_urls = ["https://anrf.gov.in/"]
    allowed_hosts = ("anrf.gov.in", "anrfonline.in", "serbonline.in")
    default_academic_only = True
    application_portal = "https://www.anrfonline.in/ANRF/HomePage"

    def is_call_link(self, text: str, href: str) -> bool:
        return super().is_call_link(text, href) or (len(text) > 6 and bool(ANRF_PROGRAMME.search(text)))

    def parse_listing(self, soup: BeautifulSoup, listing_url: str) -> list[CallItem]:
        items = super().parse_listing(soup, listing_url)
        from urllib.parse import urljoin
        for m in soup.select("marquee a[href], .news a[href], .whats-new a[href], .announcement a[href]"):
            t = m.get_text(" ", strip=True)
            u = urljoin(listing_url, m["href"])
            if t and self.is_call_link(t, u) and all(i.url != u for i in items):
                it = CallItem(title=t[:400], url=u, listing_url=listing_url, date_text=t)
                if self.is_pdf(u):
                    it.pdf_links.append((t, u))
                items.append(it)
        # Plain-text announcements without links (common on the ANRF home page)
        seen = {i.title.lower() for i in items}
        for el in soup.find_all(["p", "li", "div", "span", "h3", "h4", "h5"]):
            if el.find(["p", "li", "div"]):
                continue  # leaf-ish blocks only
            text = el.get_text(" ", strip=True)
            if not (25 <= len(text) <= 500) or not ANNOUNCE.search(text) or not CALL_KEYWORDS.search(text):
                continue
            title = re.split(r"(?<=[.:])\s|\s[-–]\s", text)[0][:200]
            if title.lower() in seen:
                continue
            seen.add(title.lower())
            items.append(CallItem(title=title, url=listing_url, listing_url=listing_url, date_text=text,
                                  page_text=text, closing_hint=extract_deadline(text),
                                  application_url=self.application_portal))
        for it in items:
            it.application_url = it.application_url or self.application_portal
        return items
