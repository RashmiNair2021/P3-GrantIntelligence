"""Polite, robust base scraper.

* Honours robots.txt and a per-host delay.
* Retries with exponential back-off, timeouts, conditional GET caching.
* Never bypasses authentication or CAPTCHAs: login/captcha pages are skipped.
* Optional Playwright rendering for permitted dynamic pages.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date  # noqa: F401  (used in CallItem annotations)
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from config.settings import get_settings
from processing.deduplication import canonical_url, sha256_bytes

log = logging.getLogger(__name__)

CALL_KEYWORDS = re.compile(
    r"(call for (?:proposals?|applications?)|\bcfp\b|invit(?:ing|ation) (?:of )?(?:proposals?|applications?)|"
    r"request for proposals?|\brfp\b|funding opportunit|grant|fellowship|scheme|challenge|"
    r"programme|program\b|corrigendum|extension of (?:last|due) date|advertisement)", re.I)
SKIP_LINK = re.compile(r"(login|signin|sign-in|captcha|register\.aspx|javascript:|mailto:|tel:|#$)", re.I)
NOT_CALL = re.compile(r"\b(recruitment|vacanc\w*|deputation|posts?\b|tender|walk-in|interview|"
                      r"result of|selected candidates|office (?:order|memorandum)|holiday)", re.I)
GENERIC_ANCHOR = re.compile(r"^(details?|download|view|click here|read more|more|link|pdf|open|here)"
                            r"(\s*\(.*\))?$", re.I)
BLOCK_PAGE = re.compile(r"(captcha|are you a robot|access denied|please log ?in)", re.I)


@dataclass
class CallItem:
    title: str
    url: str
    listing_url: str
    date_text: str = ""
    pdf_links: list[tuple[str, str]] = field(default_factory=list)  # (title, url)
    page_text: str = ""
    application_url: str = ""
    opening_hint: "date | None" = None   # from listing columns (e.g. DST "Start Date")
    closing_hint: "date | None" = None   # from listing columns (e.g. DST "End Date")


class BaseScraper:
    code = "BASE"
    agency_name = ""
    ministry = ""
    home_url = ""
    listing_urls: list[str] = []
    allowed_hosts: tuple[str, ...] = ()

    def __init__(self, source_cfg: dict | None = None, session: requests.Session | None = None) -> None:
        self.settings = get_settings()
        if source_cfg:
            self.code = source_cfg.get("code", self.code)
            self.agency_name = source_cfg.get("name", self.agency_name)
            self.ministry = source_cfg.get("ministry", self.ministry)
            self.home_url = source_cfg.get("home_url", self.home_url)
            self.listing_urls = source_cfg.get("listing_urls") or self.listing_urls
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": self.settings.user_agent,
                                     "Accept-Language": "en-IN,en;q=0.9"})
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last_hit: dict[str, float] = {}
        self.cache_dir = Path(self.settings.documents_dir) / "_http_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.errors: list[str] = []
        self.pages_fetched = 0

    # ------------------------------------------------------------ politeness
    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = RobotFileParser()
            try:
                r = self.session.get(base + "/robots.txt", timeout=self.settings.request_timeout)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                else:
                    rp = None  # no robots file -> allowed
            except requests.RequestException:
                rp = None
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.settings.user_agent, url)

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        wait = self.settings.request_delay_seconds - (time.time() - self._last_hit.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        self._last_hit[host] = time.time()

    def _cache_meta(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha1(url.encode()).hexdigest() + ".json")

    # --------------------------------------------------------------- fetch
    def fetch(self, url: str, binary: bool = False) -> requests.Response | None:
        if not self.allowed(url):
            self.errors.append(f"robots.txt disallows {url}")
            return None
        headers = {}
        meta_path = self._cache_meta(url)
        meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        if meta.get("etag"):
            headers["If-None-Match"] = meta["etag"]
        if meta.get("last_modified"):
            headers["If-Modified-Since"] = meta["last_modified"]
        for attempt in range(self.settings.max_retries):
            self._throttle(url)
            try:
                r = self.session.get(url, timeout=self.settings.request_timeout, headers=headers)
                if r.status_code == 304 and meta.get("body_path") and Path(meta["body_path"]).exists():
                    r._content = Path(meta["body_path"]).read_bytes()
                    r.status_code = 200
                if r.status_code in (429, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                if r.status_code in (401, 403):
                    self.errors.append(f"Access restricted ({r.status_code}) at {url}; skipped.")
                    return None
                r.raise_for_status()
                self.pages_fetched += 1
                body_path = self.cache_dir / (hashlib.sha1(url.encode()).hexdigest() + ".body")
                body_path.write_bytes(r.content)
                meta_path.write_text(json.dumps({"etag": r.headers.get("ETag"),
                                                 "last_modified": r.headers.get("Last-Modified"),
                                                 "body_path": str(body_path)}))
                if not binary and BLOCK_PAGE.search(r.text[:5000]) and "<form" in r.text.lower():
                    self.errors.append(f"Login/CAPTCHA page at {url}; not bypassed.")
                    return None
                return r
            except requests.RequestException as e:
                delay = 2 ** attempt * 2
                log.warning("[%s] fetch %s failed (%s), retry in %ss", self.code, url, e, delay)
                time.sleep(delay)
        self.errors.append(f"Failed to fetch {url} after {self.settings.max_retries} attempts")
        return None

    def render(self, url: str) -> str | None:
        """Playwright rendering for permitted dynamic pages (optional)."""
        if not self.settings.use_playwright or not self.allowed(url):
            return None
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                b = p.chromium.launch()
                pg = b.new_page(user_agent=self.settings.user_agent)
                pg.goto(url, timeout=self.settings.request_timeout * 1000, wait_until="networkidle")
                html = pg.content()
                b.close()
                return html
        except Exception as e:
            self.errors.append(f"Playwright render failed for {url}: {e}")
            return None

    def soup(self, url: str) -> BeautifulSoup | None:
        r = self.fetch(url)
        html = r.text if r is not None else None
        if html and len(BeautifulSoup(html, "lxml").get_text(strip=True)) < 200:
            html = self.render(url) or html
        return BeautifulSoup(html, "lxml") if html else None

    # ------------------------------------------------------------- parsing
    @staticmethod
    def is_pdf(url: str) -> bool:
        return urlparse(url).path.lower().endswith(".pdf")

    def is_call_link(self, text: str, href: str) -> bool:
        if NOT_CALL.search(text or ""):
            return False
        return bool(text) and len(text) > 8 and not SKIP_LINK.search(href) and bool(
            CALL_KEYWORDS.search(text) or CALL_KEYWORDS.search(href))

    @staticmethod
    def row_title(a) -> str:
        row = a.find_parent(["tr", "li"])
        if not row:
            return ""
        cells = row.find_all(["td", "th"]) or [row]
        texts = [c.get_text(" ", strip=True) for c in cells]
        texts = [t for t in texts if t and not re.fullmatch(r"[\d./\- ]+", t) and not GENERIC_ANCHOR.match(t)]
        return max(texts, key=len)[:400] if texts else ""

    def _row_text(self, a) -> str:
        row = a.find_parent(["tr", "li", "div", "p"])
        return row.get_text(" ", strip=True)[:500] if row else ""

    def parse_listing(self, soup: BeautifulSoup, listing_url: str) -> list[CallItem]:
        items: dict[str, CallItem] = {}
        scope = soup.select_one("main, #content, .content, .region-content, article") or soup
        for a in scope.find_all("a", href=True):
            text = a.get_text(" ", strip=True) or a.get("title", "")
            href = urljoin(listing_url, a["href"])
            if not text or GENERIC_ANCHOR.match(text):
                # links like "Details"/"Download": take the title from the table row instead
                text = self.row_title(a) or text
            if not self.is_call_link(text, href):
                continue
            if self.allowed_hosts and urlparse(href).netloc.removeprefix("www.") not in self.allowed_hosts:
                # external portals are kept as application links, not crawled
                continue
            key = canonical_url(href)
            if key in items:
                continue
            row = self._row_text(a)
            item = CallItem(title=text[:400], url=href, listing_url=listing_url, date_text=row)
            if self.is_pdf(href):
                item.pdf_links.append((text, href))
            items[key] = item
        return list(items.values())

    def enrich_item(self, item: CallItem) -> CallItem:
        """Open an HTML call page to collect its text, PDFs and application link."""
        if self.is_pdf(item.url):
            return item
        s = self.soup(item.url)
        if not s:
            return item
        body = s.select_one(".staticpage-wrapper, main, #content, .content, article") or s
        item.page_text = body.get_text("\n", strip=True)[:30000]
        for a in body.find_all("a", href=True):
            href = urljoin(item.url, a["href"])
            t = a.get_text(" ", strip=True)
            if self.is_pdf(href):
                item.pdf_links.append((t or "Document", href))
            elif re.search(r"(apply|online (?:submission|portal|application)|submit)", t, re.I) and not SKIP_LINK.search(href):
                item.application_url = item.application_url or href
        return item

    def download_pdf(self, url: str) -> tuple[bytes, str] | None:
        r = self.fetch(url, binary=True)
        if r is None or not r.content.startswith(b"%PDF"):
            return None
        if len(r.content) > 40 * 1024 * 1024:
            self.errors.append(f"PDF too large, skipped: {url}")
            return None
        return r.content, sha256_bytes(r.content)

    # ---------------------------------------------------------------- run
    def discover(self) -> list[CallItem]:
        items: list[CallItem] = []
        urls = list(dict.fromkeys(self.listing_urls or [self.home_url]))
        for u in urls:
            s = self.soup(u)
            if s:
                items.extend(self.parse_listing(s, u))
        if not items and self.home_url and self.home_url not in urls:
            s = self.soup(self.home_url)
            if s:
                items.extend(self.parse_listing(s, self.home_url))
        seen, unique = set(), []
        for it in items:
            k = canonical_url(it.url)
            if canonical_url(it.url) == canonical_url(it.listing_url):
                k += "|" + it.title.lower()  # link-less announcements on the same page
            if k not in seen:
                seen.add(k)
                unique.append(it)
        return unique
