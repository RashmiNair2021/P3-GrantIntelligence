"""DST – Department of Science and Technology scraper.

Verified structure (Dec 2026): https://dst.gov.in/call-for-proposals is a
Drupal table "Title | Attachment | Start Date | End Date" (dd/mm/yyyy). Titles
link to detail pages under /callforproposals/<slug> whose "Date:" field reads
"Monday, April 20, 2026 to Friday, June 5, 2026". Applications are submitted on
https://onlinedst.gov.in (e-PMS). Rows mentioning corrigendum/extension are
linked to their parent call by the manager.
"""
from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from processing.deadline_validator import parse_dates
from scrapers.base_scraper import BaseScraper, CallItem


class DSTScraper(BaseScraper):
    code = "DST"
    agency_name = "Department of Science and Technology"
    ministry = "Ministry of Science and Technology"
    home_url = "https://dst.gov.in/"
    listing_urls = ["https://dst.gov.in/call-for-proposals"]
    allowed_hosts = ("dst.gov.in", "onlinedst.gov.in")

    @staticmethod
    def _column_index(table) -> dict[str, int]:
        head = table.find("thead") or table.find("tr")
        cols = [c.get_text(" ", strip=True).lower() for c in head.find_all(["th", "td"])] if head else []
        idx = {}
        for i, c in enumerate(cols):
            if "title" in c:
                idx["title"] = i
            elif "start" in c:
                idx["start"] = i
            elif "end" in c or "last" in c or "closing" in c:
                idx["end"] = i
        return idx

    @staticmethod
    def _cell_date(cells, i):
        if i is None or i >= len(cells):
            return None
        found = parse_dates(cells[i].get_text(" ", strip=True))
        return found[0][0] if found else None

    def parse_listing(self, soup: BeautifulSoup, listing_url: str) -> list[CallItem]:
        items = []
        for table in soup.find_all("table"):
            idx = self._column_index(table)
            for tr in table.find_all("tr"):
                cells = tr.find_all("td")
                if len(cells) < 2:
                    continue
                tcell = cells[idx.get("title", 0)]
                title = tcell.get_text(" ", strip=True)
                if not title or len(title) < 8:
                    continue
                link = tcell.find("a", href=True) or tr.find("a", href=True)
                href = urljoin(listing_url, link["href"]) if link else listing_url
                it = CallItem(title=title[:400], url=href, listing_url=listing_url,
                              date_text=tr.get_text(" ", strip=True)[:500],
                              opening_hint=self._cell_date(cells, idx.get("start")),
                              closing_hint=self._cell_date(cells, idx.get("end")),
                              application_url="https://onlinedst.gov.in/")
                for a in tr.find_all("a", href=True):
                    u = urljoin(listing_url, a["href"])
                    if self.is_pdf(u):
                        it.pdf_links.append((title, u))
                items.append(it)
        return items or super().parse_listing(soup, listing_url)
