"""Application-readiness scoring and checklist generation."""
from __future__ import annotations

from database.schemas import STAGES, EligibilityReport, FundingSchema, StartupProfileSchema

BASE_DOCS = ["Project Proposal / Detailed Project Report", "Pitch Deck", "Budget Breakdown",
             "Founder CVs", "Certificate of Incorporation", "PAN", "Bank Details"]


def readiness(p: StartupProfileSchema, s: FundingSchema | None = None,
              elig: EligibilityReport | None = None) -> tuple[float, list[str], list[dict]]:
    """Return (score 0-100, missing items, checklist[{item, done, why}])."""
    checklist: list[dict] = []

    def item(name: str, done: bool | None, why: str) -> None:
        checklist.append({"item": name, "done": bool(done), "unknown": done is None, "why": why})

    item("Clear problem statement", bool(p.problem_statement), "Reviewers look for a well-defined problem.")
    item("Defined funding requirement", p.funding_required_inr is not None, "Budget must match the call's limits.")
    item("Funding purpose stated", bool(p.funding_purpose), "Align budget heads with allowed expenditure.")
    item("Prototype or proof of concept",
         None if not p.stage else (p.stage in STAGES and STAGES.index(p.stage) >= 1),
         "Most innovation grants expect at least a PoC.")
    item("Registered entity", p.incorporation_status, "Many startup grants require incorporation.")
    if not s or s.dpiit_recognition_required is not False:
        item("DPIIT recognition", p.dpiit_recognition, "Often mandatory for startup schemes.")
    if s and s.incubator_required:
        item("Incubator association", p.incubation_status, "Required by this call.")
    if s and (s.academic_partner_required or s.is_research_grant_academic_only):
        item("Academic partner / PI", p.academic_collaboration, "Required for academic-route grants.")
    docs = (s.required_documents if s and s.required_documents else BASE_DOCS)
    have = {d.lower() for d in p.available_documents}
    for d in docs:
        item(f"Document: {d}", d.lower() in have, "Listed in official requirements." if s and s.required_documents
             else "Commonly requested.")
    done = sum(c["done"] for c in checklist)
    score = round(100 * done / max(1, len(checklist)), 1)
    if elig and elig.status == "RED":
        score = min(score, 20.0)
    missing = [c["item"] for c in checklist if not c["done"]]
    return score, missing, checklist


def action_plan(p: StartupProfileSchema, elig: EligibilityReport, s: FundingSchema) -> list[str]:
    steps = []
    for c in elig.checks:
        if c.result in ("conditional", "unknown", "mismatch") and (c.corrective_action or c.missing_information):
            steps.append(c.corrective_action or f"Provide/confirm: {c.missing_information}")
    _, missing, _ = readiness(p, s, elig)
    steps += [f"Prepare {m.removeprefix('Document: ')}" for m in missing if m.startswith("Document:")]
    if s.closing_date:
        steps.append(f"Submit well before the deadline ({s.closing_date:%d %b %Y}, IST) via the official portal.")
    steps.append("Re-read the official guidelines and any corrigenda before submission.")
    return list(dict.fromkeys(steps))
