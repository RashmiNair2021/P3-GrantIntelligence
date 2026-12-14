"""DBT – Department of Biotechnology scraper.

Verified structure (Dec 2026): https://dbtindia.gov.in/latest-announcement is
a numbered table "S.No | Title | Details | Date" where every link reads
"Details"; the title therefore comes from the row, and the date column is the
posting date (not the deadline). Startup/industry biotech calls are often run
with BIRAC; those links are recorded but not crawled here.
"""
from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scrapers.base_scraper import GENERIC_ANCHOR, BaseScraper, CallItem


class DBTScraper(BaseScraper):
    code = "DBT"
    agency_name = "Department of Biotechnology"
    ministry = "Ministry of Science and Technology"
    home_url = "https://dbtindia.gov.in/"
    listing_urls = ["https://dbtindia.gov.in/latest-announcement"]
    allowed_hosts = ("dbtindia.gov.in", "dbtepromis.nic.in", "birac.nic.in")

    def parse_listing(self, soup: BeautifulSoup, listing_url: str) -> list[CallItem]:
        items, seen = [], set()
        for row in soup.select("table tr, .views-row, li"):
            a = row.find("a", href=True)
            if not a:
                continue
            text = a.get_text(" ", strip=True)
            title = self.row_title(a) if (not text or GENERIC_ANCHOR.match(text)) else text
            href = urljoin(listing_url, a["href"])
            if not title or not self.is_call_link(title, href) or href in seen:
                continue
            seen.add(href)
            it = CallItem(title=title[:400], url=href, listing_url=listing_url,
                          date_text=row.get_text(" ", strip=True)[:500])
            if self.is_pdf(href):
                it.pdf_links.append((title, href))
            items.append(it)
        return items or super().parse_listing(soup, listing_url)
