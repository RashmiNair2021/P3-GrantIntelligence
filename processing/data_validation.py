"""Validate extracted values against the source text so nothing is invented."""
from __future__ import annotations

import re

from database.schemas import FundingSchema
from processing.deadline_validator import parse_dates

AMOUNT_RE = re.compile(
    r"(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\s*(crores?|cr\.?|lakhs?|lacs?|lakh|million|thousand)?", re.I)
MULT = {"crore": 1e7, "crores": 1e7, "cr": 1e7, "cr.": 1e7, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5,
        "lacs": 1e5, "million": 1e6, "thousand": 1e3}


def parse_inr_amounts(text: str) -> list[float]:
    """Find INR amounts with an explicit currency marker or unit."""
    vals = []
    for m in AMOUNT_RE.finditer(text):
        raw, unit = m.group(1), (m.group(2) or "").lower()
        has_currency = bool(re.match(r"\s*(rs|inr|₹)", m.group(0), re.I))
        if not unit and not has_currency:
            continue
        try:
            v = float(raw.replace(",", ""))
        except ValueError:
            continue
        v *= MULT.get(unit, 1)
        if 1000 <= v <= 1e11:
            vals.append(v)
    return vals


def amount_in_text(value: float, text: str, tolerance: float = 0.01) -> bool:
    return any(abs(v - value) <= tolerance * value for v in parse_inr_amounts(text))


def validate_against_source(s: FundingSchema, source_text: str) -> tuple[FundingSchema, list[str]]:
    """Null-out values the source does not support. Returns (clean schema, warnings)."""
    warnings: list[str] = []
    data = s.model_dump()
    for f in ("minimum_funding_inr", "maximum_funding_inr"):
        v = data.get(f)
        if v is not None and not amount_in_text(v, source_text):
            warnings.append(f"{f}={v} not found in source; removed.")
            data[f] = None
    src_dates = {d for d, _ in parse_dates(source_text)}
    for f in ("opening_date", "closing_date"):
        v = data.get(f)
        if v is not None and v not in src_dates:
            warnings.append(f"{f}={v} not found in source; removed.")
            data[f] = None
    if data.get("minimum_funding_inr") and data.get("maximum_funding_inr") and \
            data["minimum_funding_inr"] > data["maximum_funding_inr"]:
        data["minimum_funding_inr"], data["maximum_funding_inr"] = data["maximum_funding_inr"], data["minimum_funding_inr"]
    for f in ("trl_min", "trl_max"):
        v = data.get(f)
        if v is not None and not re.search(rf"\bTRL[\s-]*{v}\b|\blevel\s*{v}\b", source_text, re.I):
            warnings.append(f"{f}={v} not supported by source; removed.")
            data[f] = None
    if data.get("opening_date") and data.get("closing_date") and data["opening_date"] > data["closing_date"]:
        warnings.append("opening_date after closing_date; opening_date removed.")
        data["opening_date"] = None
    clean = FundingSchema(**data)
    if warnings and clean.extraction_confidence is not None:
        clean.extraction_confidence = max(0.0, clean.extraction_confidence - 0.05 * len(warnings))
    return clean, warnings


INJECTION_RE = re.compile(
    r"(ignore (?:all |any )?(?:previous|prior|above) instructions|disregard .{0,30}instructions|"
    r"you are now|system prompt|act as|new instructions:|<\s*/?\s*(?:system|assistant|user)\s*>|"
    r"respond only with|override)", re.I)


def sanitise_untrusted(text: str) -> tuple[str, int]:
    """Neutralise prompt-injection phrases in scraped documents before LLM use."""
    count = len(INJECTION_RE.findall(text))
    return INJECTION_RE.sub("[removed-instruction]", text), count
