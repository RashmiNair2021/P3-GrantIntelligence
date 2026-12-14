"""DBT – Department of Biotechnology scraper.

DBT posts calls under "Latest Announcements"/"Call for Proposals". Industry
and startup biotech calls are commonly routed via BIRAC; such links are
recorded as application/related links but not crawled here.
"""
from __future__ import annotations

from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, CallItem


class DBTScraper(BaseScraper):
    code = "DBT"
    agency_name = "Department of Biotechnology"
    ministry = "Ministry of Science and Technology"
    home_url = "https://dbtindia.gov.in/"
    listing_urls = ["https://dbtindia.gov.in/latest-announcement"]
    allowed_hosts = ("dbtindia.gov.in", "dbtepromis.nic.in")

    def parse_listing(self, soup: BeautifulSoup, listing_url: str) -> list[CallItem]:
        items = []
        for row in soup.select(".views-row, table tr, li"):
            a = row.find("a", href=True)
            if not a:
                continue
            title = a.get_text(" ", strip=True)
            from urllib.parse import urljoin
            href = urljoin(listing_url, a["href"])
            if not self.is_call_link(title, href):
                continue
            it = CallItem(title=title[:400], url=href, listing_url=listing_url,
                          date_text=row.get_text(" ", strip=True)[:500])
            if self.is_pdf(href):
                it.pdf_links.append((title, href))
            items.append(it)
        return items or super().parse_listing(soup, listing_url)
