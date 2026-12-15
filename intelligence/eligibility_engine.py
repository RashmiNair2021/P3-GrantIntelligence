"""Deterministic eligibility verification (independent of any LLM opinion).

Status rules
------------
RED     – a mandatory condition fails and cannot be met by collaboration/action
          (deadline passed, withdrawn, age limit exceeded, geography excluded,
          applicant category not admitted).
ORANGE  – eligible only through collaboration (e.g. academic-only grants via a
          university PI) or after meeting a condition (DPIIT, incubation...).
YELLOW  – no failures, but mandatory information about the user is missing.
GREY    – the scheme's own criteria could not be extracted/verified.
GREEN   – every stated mandatory criterion is verified as met.
"""
from __future__ import annotations

import re
from datetime import date

from database.schemas import (STAGES, CriterionCheck, EligibilityReport, FundingSchema, SourceReference,
                              StartupProfileSchema)
from intelligence import domain_classifier as dc
from processing import deadline_validator as dv

LABELS = {"GREEN": "Meets Verified Eligibility Criteria",
          "YELLOW": "Potentially Eligible / Additional Information Required",
          "ORANGE": "Eligible Through Collaboration or After Meeting Conditions",
          "RED": "Currently Ineligible",
          "GREY": "Eligibility Cannot Be Verified"}
INDUSTRY_TYPES = {"Startups", "MSMEs", "Companies", "Individual Innovators"}
ACADEMIC_TYPES = {"Academic Institutions", "Research Institutions", "Individual Researchers / Faculty"}


def _src(s: FundingSchema, *keywords: str) -> SourceReference | None:
    for r in s.source_references:
        if r.excerpt and any(re.search(k, r.excerpt, re.I) for k in keywords):
            return r
    url = s.official_pdf_url or s.source_url
    return SourceReference(url=url, document_title=s.scheme_name) if url else None


def _yn(v: bool | None) -> str:
    return "Not provided" if v is None else ("Yes" if v else "No")


def evaluate(s: FundingSchema, p: StartupProfileSchema, today: date | None = None) -> EligibilityReport:
    checks: list[CriterionCheck] = []
    add = checks.append
    is_academic_user = (p.entity_type or "").startswith("Academic")

    # 1. Applicant category / academic-only research grants
    academic_only = s.is_research_grant_academic_only is True or (
        bool(s.applicant_types) and not (set(s.applicant_types) & INDUSTRY_TYPES)
        and bool(set(s.applicant_types) & ACADEMIC_TYPES))
    direct = None if not s.applicant_types and s.is_research_grant_academic_only is None else not academic_only
    if "fellowship" in s.scheme_name.lower():
        direct = False
        add(CriterionCheck(criterion="Individual fellowship", official_requirement="Confirm personal qualifications and host requirements in the fellowship guidelines.",
            user_status=p.entity_type or "Not provided", result="mismatch" if p.entity_type in ("LLP", "Private Limited Company", "Partnership Firm") else "unknown", mandatory=True,
            missing_information="Individual applicant qualifications", source=_src(s, r"fellowship")))
    elif academic_only:
        if is_academic_user:
            add(CriterionCheck(criterion="Applicant category", official_requirement="Academic / research institutions "
                               "(principal investigator based)", user_status=p.entity_type or "", result="match",
                               source=_src(s, r"universit|academic|institut|faculty|scientist")))
        else:
            add(CriterionCheck(
                criterion="Applicant category",
                official_requirement="Proposal must be submitted by an academic/research institution "
                                     "(Principal Investigator). Not directly open to startups.",
                user_status=p.entity_type or ("Startup" if p.incorporation_status else "Startup / innovator"),
                result="conditional",
                corrective_action="Partner with a university or research institute whose faculty member applies "
                                  "as PI, with your startup as industry collaborator if the guidelines permit.",
                source=_src(s, r"universit|academic|institut|faculty|scientist|principal investigator")))
    elif s.applicant_types:
        add(CriterionCheck(criterion="Applicant category", official_requirement=", ".join(s.applicant_types),
                           user_status=p.entity_type or ("Registered startup" if p.incorporation_status else "Not provided"),
                           result="match" if (p.incorporation_status or p.entity_type) else "unknown",
                           missing_information=None if (p.incorporation_status or p.entity_type) else "Entity type",
                           source=_src(s, r"eligib|startup|compan|msme")))
    else:
        add(CriterionCheck(criterion="Applicant category", official_requirement="Not specified in extracted source",
                           user_status=p.entity_type or "Not provided", result="unknown", mandatory=True,
                           missing_information="Official applicant category", corrective_action="Read the official guidelines."))

    # 2. Registration
    if s.incorporation_required:
        r = "match" if p.incorporation_status else ("unknown" if p.incorporation_status is None else "conditional")
        add(CriterionCheck(criterion="Startup registration", official_requirement="Must be an incorporated entity",
                           user_status=_yn(p.incorporation_status), result=r,
                           missing_information="Registration status" if r == "unknown" else None,
                           corrective_action="Incorporate as a Private Limited Company or LLP." if r == "conditional" else None,
                           source=_src(s, r"incorporat|registered")))

    # 3. DPIIT
    if s.dpiit_recognition_required:
        r = "match" if p.dpiit_recognition else ("unknown" if p.dpiit_recognition is None else "conditional")
        add(CriterionCheck(criterion="DPIIT recognition", official_requirement="DPIIT-recognised startup",
                           user_status=_yn(p.dpiit_recognition), result=r,
                           missing_information="DPIIT status" if r == "unknown" else None,
                           corrective_action="Apply for DPIIT recognition on the Startup India portal." if r == "conditional" else None,
                           source=_src(s, r"dpiit")))

    # 4. Startup age
    if s.maximum_startup_age_years:
        if p.startup_age_years is None:
            r = "unknown" if p.incorporation_status is not False else "not_applicable"
        else:
            r = "match" if p.startup_age_years <= s.maximum_startup_age_years else "mismatch"
        add(CriterionCheck(criterion="Startup age", official_requirement=f"≤ {s.maximum_startup_age_years:g} years "
                           "from incorporation", user_status="Not provided" if p.startup_age_years is None
                           else f"{p.startup_age_years:g} years", result=r,
                           missing_information="Years since incorporation" if r == "unknown" else None,
                           corrective_action="Not eligible: age limit exceeded." if r == "mismatch" else None,
                           source=_src(s, r"years?")))

    # 5. Stage
    if s.startup_stage:
        if not p.stage:
            r = "unknown"
        else:
            ui = STAGES.index(p.stage) if p.stage in STAGES else None
            allowed = [STAGES.index(x) for x in s.startup_stage if x in STAGES]
            r = "match" if (ui is not None and allowed and min(allowed) - 1 <= ui <= max(allowed) + 1) else "mismatch"
        add(CriterionCheck(criterion="Development stage", official_requirement=", ".join(s.startup_stage),
                           user_status=p.stage or "Not provided", result=r, mandatory=False,
                           missing_information="Development stage" if r == "unknown" else None,
                           corrective_action="Stage differs from the call's focus; confirm in guidelines." if r == "mismatch" else None,
                           source=_src(s, r"prototype|stage|concept|mvp")))

    # 6. TRL
    if s.trl_min or s.trl_max:
        lo, hi = s.trl_min or 1, s.trl_max or 9
        if p.trl is None:
            r = "unknown"
        else:
            r = "match" if lo <= p.trl <= hi else ("conditional" if p.trl < lo else "mismatch")
        add(CriterionCheck(criterion="Technology Readiness Level", official_requirement=f"TRL {lo}–{hi}",
                           user_status=f"TRL {p.trl}" if p.trl else "Not provided", result=r,
                           missing_information="TRL" if r == "unknown" else None,
                           corrective_action=f"Reach TRL {lo} before applying." if r == "conditional" else None,
                           source=_src(s, r"trl")))

    # 7. Funding amount (non-mandatory compatibility)
    if s.maximum_funding_inr:
        if p.funding_required_inr is None:
            r, act = "unknown", None
        elif p.funding_required_inr <= s.maximum_funding_inr:
            r, act = "match", None
        else:
            r, act = "conditional", "Requirement exceeds the maximum; plan co-funding or phase the budget."
        add(CriterionCheck(criterion="Funding amount", official_requirement=f"Up to ₹{s.maximum_funding_inr:,.0f}",
                           user_status="Not provided" if p.funding_required_inr is None else f"₹{p.funding_required_inr:,.0f}",
                           result=r, mandatory=False, corrective_action=act,
                           missing_information="Funding requirement" if r == "unknown" else None,
                           source=_src(s, r"₹|rs\.?|inr|lakh|crore")))

    # 8. Domain (non-mandatory)
    if s.research_domains:
        rel = dc.related_score(p.domains, s.research_domains)
        add(CriterionCheck(criterion="Research domain", official_requirement=", ".join(s.research_domains[:6]),
                           user_status=", ".join(p.domains[:6]) or "Not provided",
                           result="match" if rel >= 0.3 else ("unknown" if not p.domains else "mismatch"),
                           mandatory=False, source=_src(s, r"domain|area|sector|thrust")))

    # 9. Geography
    if s.geographical_restrictions:
        if not p.location:
            r = "unknown"
        else:
            r = "match" if any(g.lower() in p.location.lower() or p.location.lower() in g.lower()
                               for g in s.geographical_restrictions) else "mismatch"
        add(CriterionCheck(criterion="Geographical restriction", official_requirement=", ".join(s.geographical_restrictions),
                           user_status=p.location or "Not provided", result=r,
                           missing_information="State of operation" if r == "unknown" else None,
                           corrective_action="Not eligible for this region." if r == "mismatch" else None,
                           source=_src(s, r"located|state|region")))

    # 10. Academic partner
    if s.academic_partner_required and not academic_only:
        r = "match" if p.academic_collaboration else ("unknown" if p.academic_collaboration is None else "conditional")
        add(CriterionCheck(criterion="Academic partnership", official_requirement="Academic institution partner required",
                           user_status=_yn(p.academic_collaboration), result=r,
                           corrective_action="Sign an MoU with an academic institution." if r == "conditional" else None,
                           missing_information="Academic collaboration" if r == "unknown" else None,
                           source=_src(s, r"academic|universit")))

    # 11. Incubation
    if s.incubator_required:
        r = "match" if p.incubation_status else ("unknown" if p.incubation_status is None else "conditional")
        add(CriterionCheck(criterion="Incubation", official_requirement="Apply through / be associated with an incubator",
                           user_status=_yn(p.incubation_status), result=r,
                           corrective_action="Join a recognised incubator (e.g., your university's TBI)." if r == "conditional" else None,
                           missing_information="Incubation status" if r == "unknown" else None,
                           source=_src(s, r"incubat")))

    # 12. Previous government funding
    if s.previous_govt_funding_restriction:
        r = "unknown" if p.received_government_funding is None else (
            "conditional" if p.received_government_funding else "match")
        add(CriterionCheck(criterion="Previous government funding", official_requirement=s.previous_govt_funding_restriction[:200],
                           user_status=_yn(p.received_government_funding), result=r,
                           missing_information="Prior grants received" if r == "unknown" else None,
                           corrective_action="Check whether earlier grants overlap with this call's restriction." if r == "conditional" else None,
                           source=_src(s, r"received|availed")))

    # 13. Documentation (informational)
    if s.required_documents:
        have = {d.lower() for d in p.available_documents}
        missing = [d for d in s.required_documents if d.lower() not in have]
        add(CriterionCheck(criterion="Mandatory documentation", official_requirement=", ".join(s.required_documents),
                           user_status=f"{len(s.required_documents) - len(missing)}/{len(s.required_documents)} available",
                           result="match" if not missing else "conditional", mandatory=False,
                           corrective_action=("Prepare: " + ", ".join(missing)) if missing else None,
                           source=_src(s, r"document|certificate")))

    # 14. Deadline / status
    st = dv.classify_status(s, today)
    dl_req = f"Apply by {s.closing_date:%d %b %Y} (IST)" if s.closing_date else ("Rolling applications" if s.is_rolling else "Not specified")
    dl_res = {"active": "match", "rolling": "match", "upcoming": "conditional", "closed": "mismatch",
              "withdrawn": "mismatch"}.get(st, "unknown")
    add(CriterionCheck(criterion="Application deadline", official_requirement=dl_req, user_status=st.replace("_", " ").title(),
                       result=dl_res, corrective_action={"closed": "Call has closed; watch for the next edition.",
                                                         "withdrawn": "Call withdrawn.",
                                                         "upcoming": "Prepare now; applications not yet open."}.get(st),
                       missing_information="Verified deadline" if dl_res == "unknown" else None,
                       source=_src(s, r"last date|deadline|closing|extended")))

    status = _status(checks, s)
    return EligibilityReport(status=status, label=LABELS[status], checks=checks, direct_startup_funding=direct,
                             summary=_summary(status, checks, direct))


def _status(checks: list[CriterionCheck], s: FundingSchema) -> str:
    mand = [c for c in checks if c.mandatory]
    if any(c.result == "mismatch" for c in mand):
        return "RED"
    info_known = bool(s.eligibility_criteria or s.applicant_types or s.dpiit_recognition_required is not None
                      or s.incorporation_required is not None or s.is_research_grant_academic_only is not None)
    if not info_known:
        return "GREY"
    if any(c.result == "conditional" for c in mand):
        return "ORANGE"
    if any(c.result == "unknown" for c in mand):
        return "YELLOW"
    return "GREEN"


def _summary(status: str, checks: list[CriterionCheck], direct: bool | None) -> str:
    fails = [c.criterion for c in checks if c.mandatory and c.result == "mismatch"]
    conds = [c.criterion for c in checks if c.result == "conditional"]
    unknown = [c.criterion for c in checks if c.mandatory and c.result == "unknown"]
    parts = [LABELS[status] + "."]
    if direct is False:
        parts.append("Direct startup funding has not been established.")
    if fails:
        parts.append("Failed: " + ", ".join(fails) + ".")
    if conds:
        parts.append("Conditions to meet: " + ", ".join(conds) + ".")
    if unknown:
        parts.append("Information needed: " + ", ".join(unknown) + ".")
    return " ".join(parts)
