"""ANRF public programme and special-call feeds. Applicant restrictions require evidence."""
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
    listing_urls = ["https://www.anrfonline.in/ANRF/HomePage"]
    allowed_hosts = ("anrf.gov.in", "anrfonline.in", "serbonline.in")
    default_academic_only = False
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

    @staticmethod
    def parse_feed(raw, url, special=False, today=None):
        """Read the public data that populates the Ongoing modal. Never execute JS."""
        import json
        from datetime import datetime, timedelta, timezone
        from urllib.parse import urljoin, urlsplit
        today = today or datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
        payload, _ = json.JSONDecoder().raw_decode(raw.split("=", 1)[1].lstrip())
        result = []
        for record in payload["items"]:
            title, code, start, end, path = next(iter(record.values()))[:5]
            start, end = [datetime.fromisoformat(x.replace("/", "-")) for x in (start, end)]
            if end.date() < today or end < start:
                continue
            target = urljoin(url, "/ANRF/" + code.lstrip("/") if special else path)
            if urlsplit(target).hostname != "www.anrfonline.in":
                continue
            item = CallItem(title, target, url, f"{title} | {start} to {end} IST",
                            opening_hint=start.date(), closing_hint=end.date(),
                            application_url=ANRFScraper.application_portal)
            item.closes_at = end.isoformat() + "+05:30"
            if ANRFScraper.is_pdf(target):
                item.pdf_links.append((title, target))
            result.append(item)
        return result

    def discover(self):
        calls = []
        for name in ("schemeinterval", "SpecialCall"):
            url = f"https://www.anrfonline.in/ANRF/resources/app_srv/serb/gl/jssrc/{name}.js"
            response = self.fetch(url)
            if response is not None:
                try:
                    calls.extend(self.parse_feed(response.content.decode("utf-8"), url, name == "SpecialCall"))
                except (ValueError, KeyError, IndexError, TypeError) as e:
                    self.errors.append(f"{url}: {e}")
        return calls
