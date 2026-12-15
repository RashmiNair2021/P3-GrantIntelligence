"""Deadline parsing and active-call classification (Indian Standard Time)."""
from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from database.schemas import FundingSchema

IST = ZoneInfo("Asia/Kolkata")
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
RECENTLY_CLOSED_DAYS = 60

_DATE_PATTERNS = [
    # 15-01-2027, 15/01/2027, 15.01.2027
    (re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b"), "dmy"),
    # 2027-01-15
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    # 15th January 2027 / 15 Jan, 2027 / 02-December-2026
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s-]+([A-Za-z]{3,9})[,.]?[\s-]+(\d{4})\b"), "dMy"),
    # January 15, 2027
    (re.compile(r"\b([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b"), "Mdy"),
]

DEADLINE_CUES = re.compile(
    r"(last date|closing date|end date|deadline|due date|open (?:un)?till|open until|submission (?:of proposals? )?(?:by|before|till|until)|"
    r"apply (?:by|before)|on or before|closes on|extended (?:up ?)?to|extended till)", re.I)
OPENING_CUES = re.compile(r"(opening date|opens on|start date|portal (?:will )?open|launch(?:ed)? on)", re.I)
EXTENSION_CUES = re.compile(r"(extend(?:ed|ion)|revised (?:last )?date|postponed)", re.I)
WITHDRAWN_CUES = re.compile(r"\b(withdrawn|cancell?ed|stands? cancelled|scrapped|kept in abeyance)\b", re.I)
ROLLING_CUES = re.compile(r"(rolling basis|open throughout the year|accepted throughout|round the year|"
                          r"no (?:fixed )?deadline|applications? (?:are )?accepted on a continuous basis)", re.I)
CORRIGENDUM_CUES = re.compile(r"\b(corrigendum|addendum|amendment|errata)\b", re.I)


def _mk(y: int, m: int, d: int) -> date | None:
    try:
        if 2000 <= y <= 2100:
            return date(y, m, d)
    except ValueError:
        return None
    return None


def parse_dates(text: str) -> list[tuple[date, int]]:
    """Return all dates with their character offset."""
    out: list[tuple[date, int]] = []
    for pat, kind in _DATE_PATTERNS:
        for m in pat.finditer(text):
            g = m.groups()
            d = None
            if kind == "dmy":
                d = _mk(int(g[2]), int(g[1]), int(g[0]))
            elif kind == "ymd":
                d = _mk(int(g[0]), int(g[1]), int(g[2]))
            elif kind == "dMy":
                mo = MONTHS.get(g[1][:3].lower())
                d = _mk(int(g[2]), mo, int(g[0])) if mo else None
            elif kind == "Mdy":
                mo = MONTHS.get(g[0][:3].lower())
                d = _mk(int(g[2]), mo, int(g[1])) if mo else None
            if d:
                out.append((d, m.start()))
    return sorted(out, key=lambda x: x[1])


def _date_near_cue(text: str, cue: re.Pattern, window: int = 160) -> date | None:
    dates = parse_dates(text)
    best = None
    for m in cue.finditer(text):
        for d, pos in dates:
            if 0 <= pos - m.start() <= window:
                # last cue wins: later text usually carries the latest amendment
                best = d
                break
    return best


RANGE_CUE = re.compile(r"\bdate\s*:", re.I)


def _date_range_end(text: str) -> date | None:
    """'Date: Monday, April 20, 2026 to Friday, June 5, 2026' -> June 5, 2026 (DST detail pages)."""
    dates = parse_dates(text)
    for m in RANGE_CUE.finditer(text):
        window = [d for d, pos in dates if 0 <= pos - m.end() <= 120]
        if len(window) >= 2:
            return window[1]
    return None


def extract_deadline(text: str) -> date | None:
    ext = _date_near_cue(text, EXTENSION_CUES)
    return ext or _date_near_cue(text, DEADLINE_CUES) or _date_range_end(text)


def extract_opening(text: str) -> date | None:
    return _date_near_cue(text, OPENING_CUES)


def is_withdrawn(text: str) -> bool:
    return bool(WITHDRAWN_CUES.search(text))


def is_rolling(text: str) -> bool:
    return bool(ROLLING_CUES.search(text))


def classify_status(s: FundingSchema, today: date | None = None) -> str:
    """Active-call rules (Section 10). Unknown deadline -> verification_required."""
    today = today or datetime.now(IST).date()
    if s.application_status == "withdrawn":
        return "withdrawn"
    if s.closes_at and today == datetime.now(IST).date() and datetime.now(IST) >= datetime.fromisoformat(s.closes_at):
        return "closed"
    if s.last_verified and not s.is_demo and (s.is_rolling or not s.closing_date or s.closing_date >= today):
        try:
            if (today - datetime.fromisoformat(s.last_verified).date()).days > 1:
                return "verification_required"
        except ValueError:
            return "verification_required"
    if s.date_conflict:
        return "verification_required"
    if s.is_rolling or s.application_status == "rolling":
        # Rolling calls are only "active" if the source currently states acceptance
        return "rolling" if s.last_verified else "verification_required"
    if s.opening_date and s.opening_date > today:
        return "upcoming"
    if s.closing_date is None:
        return "verification_required"
    if s.closing_date < today:
        return "closed"
    return "active"


def section_for(s: FundingSchema, today: date | None = None) -> str:
    today = today or datetime.now(IST).date()
    st = classify_status(s, today)
    if st in ("active",):
        return "active"
    if st == "rolling":
        return "recurring"
    if st == "upcoming":
        return "upcoming"
    if st == "closed":
        if s.closing_date and (today - s.closing_date).days <= RECENTLY_CLOSED_DAYS:
            return "recently_closed"
        return "archived"
    if st == "withdrawn":
        return "archived"
    return "verification_required"


def days_remaining(s: FundingSchema, today: date | None = None) -> int | None:
    today = today or datetime.now(IST).date()
    return (s.closing_date - today).days if s.closing_date else None
