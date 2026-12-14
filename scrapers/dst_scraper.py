"""DST – Department of Science and Technology scraper.

DST lists calls in a table (title | date | documents). Rows that mention
"corrigendum" or "extension" are kept and linked to their parent call by the
manager's change-detection step.
"""
from __future__ import annotations

from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, CallItem


class DSTScraper(BaseScraper):
    code = "DST"
    agency_name = "Department of Science and Technology"
    ministry = "Ministry of Science and Technology"
    home_url = "https://dst.gov.in/"
    listing_urls = ["https://dst.gov.in/call-for-proposals"]
    allowed_hosts = ("dst.gov.in", "onlinedst.gov.in")

    def parse_listing(self, soup: BeautifulSoup, listing_url: str) -> list[CallItem]:
        # Prefer structured table rows when present, else generic link discovery.
        items = []
        for tr in soup.select("table tr"):
            cells = tr.find_all("td")
            link = tr.find("a", href=True)
            if len(cells) < 2 or not link:
                continue
            title = cells[0].get_text(" ", strip=True) or link.get_text(" ", strip=True)
            if not title or len(title) < 8:
                continue
            from urllib.parse import urljoin
            href = urljoin(listing_url, link["href"])
            it = CallItem(title=title[:400], url=href, listing_url=listing_url,
                          date_text=tr.get_text(" ", strip=True)[:500])
            for a in tr.find_all("a", href=True):
                u = urljoin(listing_url, a["href"])
                if self.is_pdf(u):
                    it.pdf_links.append((a.get_text(" ", strip=True) or title, u))
            items.append(it)
        return items or super().parse_listing(soup, listing_url)
