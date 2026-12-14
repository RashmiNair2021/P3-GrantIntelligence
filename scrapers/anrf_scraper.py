"""ANRF – Anusandhan National Research Foundation scraper.

ANRF (successor to SERB) publishes programme calls on anrf.gov.in and runs
applications on anrfonline.in. Proposals are generally submitted by
researchers at academic/R&D institutions, so the manager flags calls as
academic-only unless the guidelines explicitly admit startups/industry.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, CallItem

ANRF_PROGRAMME = re.compile(r"(\bCRG\b|\bSRG\b|\bMATRICS\b|\bEMEQ\b|\bPAIR\b|\bMAHA\b|\bARG\b|"
                            r"\bIRG\b|fellowship|\bPMECRG\b|\bPM\s?ECRG\b|research grant|call)", re.I)


class ANRFScraper(BaseScraper):
    code = "ANRF"
    agency_name = "Anusandhan National Research Foundation"
    ministry = "Department of Science and Technology"
    home_url = "https://anrf.gov.in/"
    listing_urls = ["https://anrf.gov.in/", "https://www.anrfonline.in/"]
    allowed_hosts = ("anrf.gov.in", "anrfonline.in", "serbonline.in")
    default_academic_only = True

    def is_call_link(self, text: str, href: str) -> bool:
        return super().is_call_link(text, href) or (len(text) > 6 and bool(ANRF_PROGRAMME.search(text)))

    def parse_listing(self, soup: BeautifulSoup, listing_url: str) -> list[CallItem]:
        items = super().parse_listing(soup, listing_url)
        # marquee/news tickers are common on ANRF pages
        for m in soup.select("marquee a[href], .news a[href], .whats-new a[href], .announcement a[href]"):
            from urllib.parse import urljoin
            t = m.get_text(" ", strip=True)
            u = urljoin(listing_url, m["href"])
            if t and self.is_call_link(t, u) and all(i.url != u for i in items):
                it = CallItem(title=t[:400], url=u, listing_url=listing_url, date_text=t)
                if self.is_pdf(u):
                    it.pdf_links.append((t, u))
                items.append(it)
        return items
