"""Duplicate detection for scraped funding calls.

Signals (in order of strength): scheme id, canonical URL, document SHA-256,
normalised title + agency + call year, fuzzy title similarity and optional
semantic similarity. Different annual editions are never merged.
"""
from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

from rapidfuzz import fuzz

from database.schemas import FundingSchema

_STOP = {"the", "of", "for", "and", "a", "an", "call", "calls", "proposal", "proposals", "invitation",
         "inviting", "scheme", "programme", "program", "under", "on", "in", "to"}
_TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}
YEAR_RE = re.compile(r"\b(20\d{2})(?:\s*[-–/]\s*(?:20)?(\d{2}))?\b")


def normalise_title(title: str) -> str:
    t = YEAR_RE.sub(" ", title.lower())
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return " ".join(w for w in t.split() if w not in _STOP)


def canonical_url(url: str) -> str:
    if not url:
        return ""
    p = urlparse(url.strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if k.lower() not in _TRACKING]
    netloc = p.netloc.lower().removeprefix("www.")
    path = re.sub(r"/+$", "", p.path) or "/"
    return urlunparse(("https", netloc, path, "", urlencode(sorted(q)), ""))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def call_year(s: FundingSchema) -> int | None:
    for src in (s.scheme_name, s.scheme_description[:400]):
        m = YEAR_RE.search(src or "")
        if m:
            return int(m.group(1))
    for d in (s.closing_date, s.opening_date):
        if d:
            return d.year
    return None


def is_duplicate(a: FundingSchema, b: FundingSchema, doc_hashes_a: set[str] | None = None,
                 doc_hashes_b: set[str] | None = None, semantic_sim: float | None = None) -> bool:
    ya, yb = call_year(a), call_year(b)
    if ya and yb and ya != yb:
        return False  # different annual editions
    if a.scheme_id and b.scheme_id and a.scheme_id == b.scheme_id:
        return True
    if doc_hashes_a and doc_hashes_b and doc_hashes_a & doc_hashes_b:
        return True
    ua, ub = canonical_url(a.official_pdf_url or a.source_url), canonical_url(b.official_pdf_url or b.source_url)
    if a.official_pdf_url and b.official_pdf_url and ua == ub:
        return True
    if a.funding_agency.lower() != b.funding_agency.lower():
        return False
    ta, tb = normalise_title(a.scheme_name), normalise_title(b.scheme_name)
    if ta and ta == tb:
        return True
    ratio = fuzz.token_set_ratio(ta, tb)
    if ratio >= 92:
        return True
    if semantic_sim is not None and ratio >= 75 and semantic_sim >= 0.93:
        return True
    return False


def deduplicate(items: list[FundingSchema]) -> tuple[list[FundingSchema], int]:
    """Merge duplicates, keeping the record with the most information."""
    kept: list[FundingSchema] = []
    removed = 0
    for it in items:
        dup_idx = next((i for i, k in enumerate(kept) if is_duplicate(k, it)), None)
        if dup_idx is None:
            kept.append(it)
            continue
        removed += 1
        if _richness(it) > _richness(kept[dup_idx]):
            kept[dup_idx] = it
    return kept, removed


def _richness(s: FundingSchema) -> int:
    d = s.model_dump()
    return sum(1 for v in d.values() if v not in (None, "", [], "Not specified"))
