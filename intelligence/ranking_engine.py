"""Explainable relevance score (0–100) kept separate from eligibility.

The score measures fit, NOT the probability of receiving funding. Unknown
inputs score a neutral 0.5 and reduce the reported evidence coverage.
"""
from __future__ import annotations

from config.settings import load_json_config, ranking_weights
from database.schemas import STAGES, FundingSchema, StartupProfileSchema
from intelligence import domain_classifier as dc

NEUTRAL = 0.5


def _stage(p: StartupProfileSchema, s: FundingSchema) -> float | None:
    if not p.stage or not s.startup_stage:
        return None
    if p.stage not in STAGES:
        return None
    ui = STAGES.index(p.stage)
    dist = min(abs(ui - STAGES.index(x)) for x in s.startup_stage if x in STAGES) if any(
        x in STAGES for x in s.startup_stage) else None
    return None if dist is None else max(0.0, 1 - 0.35 * dist)


def _funding(p: StartupProfileSchema, s: FundingSchema) -> float | None:
    need, mx, mn = p.funding_required_inr, s.maximum_funding_inr, s.minimum_funding_inr
    if not need or not mx:
        return None
    if mn and need < mn:
        return max(0.2, need / mn)
    return 1.0 if need <= mx else max(0.1, mx / need)


def _tech(p: StartupProfileSchema, s: FundingSchema) -> float | None:
    if not p.technologies or not (s.technology_keywords or s.research_domains):
        return None
    pool = " ".join(s.technology_keywords + s.research_domains + [s.scheme_description]).lower()
    hits = sum(1 for t in p.technologies if t.lower() in pool)
    return min(1.0, hits / max(1, min(3, len(p.technologies))))


def _purpose(p: StartupProfileSchema, s: FundingSchema) -> float | None:
    if not p.funding_purpose:
        return None
    text = " ".join([s.scheme_description] + s.objectives + s.eligibility_criteria).lower()
    if not text.strip():
        return None
    keys = {"Product Development": ["product", "develop"], "Field Validation": ["validat", "field", "trial"],
            "Pilot Deployment": ["pilot"], "Research & Development": ["research", "r&d"],
            "Manufacturing": ["manufactur", "production"], "Market Launch": ["commerciali", "market"],
            "Hiring / Team": ["manpower", "team"], "IP / Patents": ["patent", "ip"],
            "Certification / Regulatory": ["certif", "regulat", "clinical"]}
    hits = sum(any(k in text for k in keys.get(pp, [])) for pp in p.funding_purpose)
    return hits / len(p.funding_purpose)


def _geo(p: StartupProfileSchema, s: FundingSchema) -> float | None:
    if not s.geographical_restrictions:
        return None  # No geographic evidence
    if not p.location:
        return None
    return 1.0 if any(g.lower() in p.location.lower() for g in s.geographical_restrictions) else 0.0


def relevance(p: StartupProfileSchema, s: FundingSchema, semantic: float, readiness_score: float) -> tuple[float, dict, float]:
    """Return (score 0-100, breakdown in points, evidence coverage 0-1)."""
    w = ranking_weights()
    dom_tax = dc.related_score(p.domains, s.research_domains) if s.research_domains else None
    domain = semantic if dom_tax is None else 0.35 * semantic + 0.65 * dom_tax
    comps = {"domain_relevance": domain, "stage_compatibility": _stage(p, s),
             "funding_compatibility": _funding(p, s), "technology_relevance": _tech(p, s),
             "purpose_compatibility": _purpose(p, s), "geography_compatibility": _geo(p, s),
             "application_readiness": readiness_score / 100}
    known_weight = sum(w[k] for k, v in comps.items() if v is not None)
    # Topical gate: stage/funding/geography fit only matters if the call is about the idea's area.
    gate = min(1.0, max(0.0, domain) / 0.7)
    breakdown = {k: round(100 * w[k] * (NEUTRAL if v is None else max(0.0, min(1.0, v)))
                          * (1.0 if k == "domain_relevance" else gate), 1)
                 for k, v in comps.items()}
    return round(sum(breakdown.values()), 1), breakdown, round(known_weight, 2)


def information_confidence(s: FundingSchema, coverage: float) -> float:
    ext = s.extraction_confidence if s.extraction_confidence is not None else 0.4
    refs = min(1.0, len(s.source_references) / 4)
    return round(100 * (0.5 * ext + 0.25 * coverage + 0.25 * refs), 1)


def sort_key(rec) -> tuple:
    pri = load_json_config("ranking_weights.json")["eligibility_priority"]
    urgency = rec.days_remaining if rec.days_remaining is not None and rec.days_remaining >= 0 else 10_000
    return (pri[rec.eligibility.status], -rec.relevance_score, -rec.readiness_score, urgency)
