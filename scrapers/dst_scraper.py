"""DST official CMS initiatives feed with a legacy HTML table parser."""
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
    listing_urls = ["https://www.dst.gov.in/offerings/call-for-proposals"]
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

    def discover(self):
        if not any("/offerings/" in u for u in self.listing_urls):
            return super().discover()
        items = []
        for page in range(1, 6):
            url = ("https://www.dst.gov.in/cms/wp-json/post-page/initiatives"
                   f"?limit=10&page={page}&order=&search=")
            response = self.fetch(url)
            if response is None:
                break
            data = response.json()
            for post in data["posts"]:
                if post.get("post_status") == "publish":
                    item = self.from_post(post, self.listing_urls[0])
                    for doc in post["acf_data"].get("detailed_documents") or []:
                        for file_id in doc.get("file") or []:
                            if not str(file_id).isdigit():
                                continue
                            media = self.fetch(f"https://www.dst.gov.in/cms/wp-json/post-page/post?id={file_id}")
                            if media is None:
                                continue
                            fields = media.json()["posts"]["acf_data"]
                            for key in ("pdf", "pdf_both", "pdf_file"):
                                file = fields.get(key)
                                href = file.get("url", "") if isinstance(file, dict) else ""
                                if href.startswith(("https://www.dst.gov.in/", "https://dst.gov.in/")) and self.is_pdf(href):
                                    item.pdf_links.append((fields.get("title") or item.title, href))
                                    break
                    items.append(item)
            if page >= int(data.get("total_pages", 1)):
                break
        if not items:
            self.errors.append("DST returned no published entries. Check listing layout.")
        return items

    @staticmethod
    def from_post(post, listing):
        import base64
        import re
        from processing.deadline_validator import extract_deadline
        acf = post["acf_data"]
        title = acf.get("title") or post["post_title"]
        token = base64.b64encode(f"id-{int(post['ID'])}".encode()).decode().rstrip("=")[::-1]
        url = urljoin(listing, "/offerings/initiative/details/" + post["post_name"] + "-" + token)
        body = BeautifulSoup((acf.get("description") or "") + "\n" + (acf.get("long_description") or ""), "lxml")
        text = body.get_text(" ", strip=True)
        dates = [d for d, _ in parse_dates(title)]
        start, end = None, extract_deadline(text)
        if len(dates) == 2 and " to " in title.lower():
            start, end = dates
        if m := re.search(r"start from.{0,20}", text, re.I):
            found = parse_dates(m[0])
            if found:
                start = found[0][0]
        item = CallItem(title, url, listing, title, page_text=text, opening_hint=start, closing_hint=end)
        for link in body.select("a[href]"):
            href = link["href"].strip()
            if href.startswith("https://upms.meity.gov.in"):
                item.application_url = href
            if DSTScraper.is_pdf(href) and href.startswith(("https://dst.gov.in/", "https://www.dst.gov.in/")):
                item.pdf_links.append((title, href))
        return item

    def enrich_item(self, item):
        if item.page_text:
            return item
        return super().enrich_item(item)
