"""End-to-end recommendation pipeline."""
from __future__ import annotations

from datetime import date

from database.schemas import Recommendation, StartupProfileSchema
from intelligence import domain_classifier as dc
from intelligence import eligibility_engine, explanation_engine, ranking_engine, readiness_engine
from intelligence.hybrid_retriever import get_retriever
from processing import deadline_validator as dv

MIN_SIMILARITY = 0.12
MIN_RELEVANCE = 50


def profile_query(p: StartupProfileSchema, english_text: str = "") -> str:
    return " ".join(filter(None, [english_text, p.startup_idea, p.problem_statement or "", " ".join(p.domains),
                                  " ".join(p.technologies), " ".join(p.funding_purpose), p.stage or ""]))


def recommend(p: StartupProfileSchema, english_text: str = "", filters: dict | None = None,
              today: date | None = None, limit: int = 60) -> dict[str, list[Recommendation]]:
    """Return recommendations grouped by section."""
    r = get_retriever()
    sims = r.search(profile_query(p, english_text), k=limit, filters=filters)
    sections: dict[str, list[Recommendation]] = {k: [] for k in
                                                 ("active", "upcoming", "recurring", "recently_closed",
                                                  "verification_required", "weaker")}
    for oid, sim in sims.items():
        if sim < MIN_SIMILARITY:
            continue
        s = r.schemes[oid]
        section = dv.section_for(s, today)
        if section == "archived":
            continue
        elig = eligibility_engine.evaluate(s, p, today)
        ready, missing, _ = readiness_engine.readiness(p, s, elig)
        score, breakdown, coverage = ranking_engine.relevance(p, s, sim, ready)
        rec = Recommendation(
            opportunity_id=oid, scheme=s, relevance_score=score, relevance_breakdown=breakdown,
            evidence_coverage=coverage, eligibility=elig, readiness_score=ready, readiness_missing=missing,
            information_confidence=ranking_engine.information_confidence(s, coverage),
            days_remaining=dv.days_remaining(s, today),
            why_matches=explanation_engine.why_matches(p, s, breakdown),
            missing_requirements=explanation_engine.missing_requirements(elig),
            section=section if section != "recurring" else "recurring")
        if score < MIN_RELEVANCE and dc.related_score(p.domains, s.research_domains) < 0.3:
            # weak, off-sector match: never a recommendation, but shown separately and labelled
            if section in ("active", "upcoming", "recurring"):
                rec.section = "weaker"
                sections["weaker"].append(rec)
            continue
        # Rolling calls with verified acceptance are shown with active ones.
        target = "active" if section == "recurring" and s.is_rolling and s.last_verified else section
        sections[target if target in sections else "verification_required"].append(rec)
    for k in sections:
        sections[k].sort(key=ranking_engine.sort_key)
    sections["weaker"] = sorted([r for r in sections["weaker"] if r.relevance_score >= 10],
                                key=lambda r: -r.relevance_score)[:5]
    return sections


NO_MATCH_MESSAGE = ("No verified active funding opportunities currently match your idea. "
                    "We can notify you when a suitable opportunity opens.")
