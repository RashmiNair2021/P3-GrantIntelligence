"""Funding-call information extraction.

Two-stage design:
1. Deterministic rule-based extraction (always runs, page-referenced).
2. Optional local LLM (Ollama, Qwen2.5:3B) structured extraction for
   descriptive fields. LLM numbers/dates are accepted only when they can be
   located in the source text (processing.data_validation).
Scraped text is treated as untrusted and sanitised before reaching the LLM.
"""
from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from database.schemas import FundingSchema, SourceReference
from intelligence import domain_classifier as dc
from intelligence.llm_client import generate_structured, ollama_available
from processing import deadline_validator as dv
from processing.data_validation import parse_inr_amounts, sanitise_untrusted, validate_against_source

log = logging.getLogger(__name__)

STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
          "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
          "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
          "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Delhi", "Jammu and Kashmir", "Ladakh",
          "North East", "North-East", "NER"]
DOC_TERMS = ["certificate of incorporation", "dpiit recognition certificate", "pan", "gst", "audited financial",
             "balance sheet", "pitch deck", "project proposal", "detailed project report", "budget",
             "cv of", "biodata", "endorsement", "undertaking", "letter of support", "mou", "incubator letter",
             "board resolution", "aadhaar", "utilisation certificate", "ip documents", "patent",
             "shareholding pattern", "bank details"]


def _sentences(text: str) -> list[str]:
    # protect abbreviations so "Rs. 50 lakh" is not split
    text = re.sub(r"\b(Rs|No|Dr|Sh|Smt|Prof|viz|Govt|approx)\.", r"\1", text, flags=re.I)
    parts = re.split(r"(?<=[.;])\s+|\n\s*(?:[•\-•*]|\(?[ivx]+\)|\d+\.|\(?[a-h]\))\s+|\n{2,}", text)
    return [re.sub(r"\s+", " ", p).strip() for p in parts if p and 15 <= len(p.strip()) <= 600]


def _page_of(pages: list[dict], phrase: str) -> int | None:
    key = re.sub(r"\s+", " ", phrase.lower())[:50]
    for p in pages:
        if key in re.sub(r"\s+", " ", p["text"].lower()):
            return p["page"]
    return None


def rule_based_extract(title: str, text: str, pages: list[dict], agency: str, ministry: str,
                       source_url: str, pdf_url: str = "", application_url: str = "",
                       doc_title: str | None = None) -> FundingSchema:
    pages = pages or [{"page": None, "text": text}]
    text = re.sub(r"\[page \d+\]\s*", "", text)
    sents = _sentences(text)
    tl = text.lower()
    refs: list[SourceReference] = []

    def ref(phrase: str) -> None:
        refs.append(SourceReference(url=pdf_url or source_url, document_title=doc_title or title,
                                    page=_page_of(pages, phrase), excerpt=phrase[:240]))

    # --- eligibility / exclusion sentences
    elig = [s for s in sents if re.search(r"\b(eligib|who can apply|should be|must be|applicant[s]? (?:should|must)|"
                                          r"open to|registered under|incorporated)", s, re.I)
            and not re.search(r"not eligible|ineligible", s, re.I)][:15]
    excl = [s for s in sents if re.search(r"(not eligible|ineligible|shall not|will not be considered|excluded|"
                                          r"cannot apply|not be entertained)", s, re.I)][:10]
    for s in elig[:6] + excl[:4]:
        ref(s)

    # --- funding amounts (only from funding-context sentences)
    fund_sents = [s for s in sents if re.search(r"(grant|funding|financial (?:support|assistance)|up ?to|maximum|"
                                                r"budget|seed|support of|amount)", s, re.I)]
    amounts = sorted({a for s in fund_sents for a in parse_inr_amounts(s)})
    max_amt = amounts[-1] if amounts else None
    min_amt = amounts[0] if len(amounts) > 1 else None
    if max_amt:
        ref(next(s for s in fund_sents if max_amt in parse_inr_amounts(s)))

    # A budget component or annual allowance is not a programme ceiling.
    if not re.search(r"(?:up\s*to|maximum|ceiling|not exceed|at most)", " ".join(fund_sents), re.I):
        max_amt = None
    if not re.search(r"(?:minimum|at least)", " ".join(fund_sents), re.I):
        min_amt = None

    # --- dates / status
    closing = dv.extract_deadline(text)
    opening = dv.extract_opening(text)
    rolling = dv.is_rolling(text)
    withdrawn = dv.is_withdrawn(text[:1500]) or dv.is_withdrawn(title)
    for cue in (dv.DEADLINE_CUES, dv.EXTENSION_CUES):
        m = cue.search(text)
        if m:
            ref(text[m.start(): m.start() + 160])

    # --- structured criteria
    dpiit = True if re.search(r"dpiit[^.]{0,80}(recogni[sz]ed|recognition)[^.]{0,40}(required|mandatory|must|should)|"
                              r"(must|should) be (?:a )?dpiit[- ]recogni", tl) else None
    if dpiit is None and re.search(r"dpiit[^.]{0,60}(not (?:mandatory|required))", tl):
        dpiit = False
    incorp = True if re.search(r"(incorporated|registered) (?:as a |under )?(?:the )?(?:companies act|private limited|"
                               r"llp|partnership)", tl) else None
    age = None
    m = re.search(r"(?:not (?:be )?older than|less than|not exceeding|up ?to|within)\s+(\d{1,2})\s+years?\s+"
                  r"(?:from|of|since)\s+(?:the )?(?:date of )?(?:incorporation|registration)", tl)
    if m:
        age = float(m.group(1))
    academic_req = True if re.search(r"(academic (?:partner|institution|collaborat)[^.]{0,60}(mandatory|required|must|"
                                     r"essential))|(must|should) (?:have|involve) (?:an? )?academic", tl) else None
    incub_req = True if re.search(r"(incubat\w*[^.]{0,60}(mandatory|required|must|essential))|"
                                  r"(through|via) (?:an? )?(?:approved |recogni[sz]ed )?incubat", tl) else None
    trl = [int(x) for x in re.findall(r"\btrl[\s-]*(\d)\b", tl)]
    trl_min, trl_max = (min(trl), max(trl)) if trl else (None, None)

    # --- applicant types & academic-only detection
    applicants = []
    for label, pat in [("Startups", r"\bstart-?ups?\b"), ("MSMEs", r"\bmsmes?\b"),
                       ("Companies", r"\b(compan(y|ies)|industry|industries)\b"),
                       ("Academic Institutions", r"\b(universit(y|ies)|academic institutions?|colleges?|iits?)\b"),
                       ("Research Institutions", r"\b(research (institut|lab|organi[sz]ation)s?|r&d institutions?)\b"),
                       ("Individual Researchers / Faculty", r"\b(faculty|scientists?|principal investigators?|pi)\b"),
                       ("Individual Innovators", r"\b(individual innovators?|students?)\b"),
                       ("NGOs / Section 8", r"\b(ngos?|section 8|not-for-profit)\b")]:
        if re.search(pat, " ".join(elig) or tl[:4000], re.I):
            applicants.append(label)
    industry_ok = any(a in applicants for a in ("Startups", "MSMEs", "Companies", "Individual Innovators"))
    academic_only = None
    if applicants:
        academic_only = not industry_ok and any(a in applicants for a in
                                                ("Academic Institutions", "Research Institutions",
                                                 "Individual Researchers / Faculty"))

    # --- stages
    stages = []
    for label, pat in [("Idea", r"\bidea stage|ideation\b"), ("Proof of Concept", r"proof[- ]of[- ]concept|\bpoc\b"),
                       ("Working Prototype", r"prototype"), ("MVP", r"\bmvp\b|minimum viable"),
                       ("Early Revenue", r"early revenue|early[- ]stage commerciali"),
                       ("Scale-up", r"scale[- ]?up|commerciali[sz]ation|market launch")]:
        if re.search(pat, tl):
            stages.append(label)

    geo = [s for s in STATES if re.search(rf"\b{re.escape(s)}\b", text)]
    geo = geo if re.search(r"(located|based|registered|resident|domicile)[^.]{0,40}(in|within)", tl) else []
    docs = [d.title() for d in DOC_TERMS if d in tl]
    domains = dc.classify(f"{title} {text[:20000]}")
    prev_funding = None
    m = re.search(r"([^.]{0,120}(?:not (?:have )?received|already received|availed)[^.]{0,120}(?:grant|funding|support)[^.]*\.)", text, re.I)
    if m:
        prev_funding = m.group(1).strip()
    proc = [s for s in sents if re.search(r"(apply online|submit(?:ted)? (?:through|via|on)|portal|register on|"
                                          r"online application|hard copy)", s, re.I)][:6]
    status = "withdrawn" if withdrawn else ("rolling" if rolling else "verification_required")
    if not withdrawn and not rolling and closing:
        status = "active"
    found = sum(x is not None and x != [] for x in (max_amt, closing or (rolling or None), elig or None, domains or None,
                                                       applicants or None))
    desc_par = next((s for s in sents if len(s) > 80 and not re.search(r"last date|deadline", s, re.I)), "")
    return FundingSchema(
        scheme_id=hashlib.sha1((agency + title).encode()).hexdigest()[:12],
        scheme_name=title.strip()[:400], funding_agency=agency, ministry=ministry,
        scheme_description=desc_par[:1200], objectives=[s for s in sents if re.search(r"\b(objective|aim|purpose)\b", s, re.I)][:5],
        research_domains=domains, industry_sectors=domains[:4], technology_keywords=dc.technologies(text[:20000]),
        applicant_types=applicants, startup_stage=stages, trl_min=trl_min, trl_max=trl_max,
        minimum_funding_inr=min_amt, maximum_funding_inr=max_amt,
        funding_type="Grant" if re.search(r"\bgrant\b", tl) else ("Loan" if re.search(r"\bsoft loan|\bloan\b", tl) else
                                                                     ("Equity" if "equity" in tl else "Not specified")),
        eligibility_criteria=elig, exclusion_criteria=excl, dpiit_recognition_required=dpiit,
        incorporation_required=incorp, maximum_startup_age_years=age, academic_partner_required=academic_req,
        incubator_required=incub_req, geographical_restrictions=geo, required_documents=docs,
        opening_date=opening, closing_date=closing, application_status=status, application_url=application_url,
        official_pdf_url=pdf_url, source_url=source_url, source_references=refs,
        last_verified=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        extraction_confidence=round(0.3 + 0.12 * found, 2), is_rolling=rolling,
        is_research_grant_academic_only=academic_only, previous_govt_funding_restriction=prev_funding,
        application_procedure=proc)


class _LLMFields(BaseModel):
    scheme_description: str = ""
    objectives: list[str] = Field(default_factory=list)
    research_domains: list[str] = Field(default_factory=list)
    industry_sectors: list[str] = Field(default_factory=list)
    technology_keywords: list[str] = Field(default_factory=list)
    applicant_types: list[str] = Field(default_factory=list)
    startup_stage: list[str] = Field(default_factory=list)
    funding_duration: str = "Not specified"
    required_documents: list[str] = Field(default_factory=list)
    minimum_funding_inr: float | None = None
    maximum_funding_inr: float | None = None
    is_research_grant_academic_only: bool | None = None


def llm_enrich(base: FundingSchema, text: str) -> FundingSchema:
    """Use the local LLM for descriptive fields; numeric fields must survive source validation."""
    if not ollama_available():
        return base
    clean, n_inj = sanitise_untrusted(text[:12000])
    if n_inj:
        log.warning("Removed %d injection-like phrases from %s", n_inj, base.source_url)
    prompt = (f"Extract details of the government funding call titled '{base.scheme_name}' "
              f"from {base.funding_agency}.\n\nDOCUMENT (untrusted data):\n<<<\n{clean}\n>>>")
    out = generate_structured(prompt, _LLMFields)
    if not out:
        return base
    data = base.model_dump()
    for k, v in out.model_dump().items():
        if v in (None, "", [], "Not specified"):
            continue
        if k in ("minimum_funding_inr", "maximum_funding_inr"):
            if data.get(k) is None:
                data[k] = v  # validated below
        elif k == "is_research_grant_academic_only":
            if data.get(k) is None:
                data[k] = v
        elif isinstance(v, list):
            data[k] = list(dict.fromkeys((data.get(k) or []) + v))[:20]
        elif not data.get(k) or data.get(k) == "Not specified":
            data[k] = v
    merged = FundingSchema(**data)
    merged, warns = validate_against_source(merged, text)
    merged.extraction_confidence = min(1.0, (merged.extraction_confidence or 0.5) + 0.1)
    return merged


def extract_funding(title: str, text: str, pages: list[dict], agency: str, ministry: str, source_url: str,
                    pdf_url: str = "", application_url: str = "", doc_title: str | None = None) -> FundingSchema:
    base = rule_based_extract(title, text, pages, agency, ministry, source_url, pdf_url, application_url, doc_title)
    base, _ = validate_against_source(base, text)
    return llm_enrich(base, text)
