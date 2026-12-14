"""Turn a free-text (English-normalised) startup description into a structured profile."""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from database.schemas import StartupProfileSchema
from intelligence import domain_classifier as dc
from intelligence.llm_client import generate_structured, ollama_available

CITY_STATE = {"pune": "Maharashtra", "mumbai": "Maharashtra", "nagpur": "Maharashtra", "nashik": "Maharashtra",
              "bengaluru": "Karnataka", "bangalore": "Karnataka", "mysuru": "Karnataka", "chennai": "Tamil Nadu",
              "coimbatore": "Tamil Nadu", "hyderabad": "Telangana", "kochi": "Kerala", "trivandrum": "Kerala",
              "thiruvananthapuram": "Kerala", "kozhikode": "Kerala", "ahmedabad": "Gujarat", "surat": "Gujarat",
              "kolkata": "West Bengal", "delhi": "Delhi", "new delhi": "Delhi", "noida": "Uttar Pradesh",
              "lucknow": "Uttar Pradesh", "jaipur": "Rajasthan", "bhubaneswar": "Odisha", "chandigarh": "Punjab",
              "ludhiana": "Punjab", "guwahati": "Assam", "patna": "Bihar", "bhopal": "Madhya Pradesh",
              "indore": "Madhya Pradesh", "visakhapatnam": "Andhra Pradesh", "gurugram": "Haryana"}
STATES = ["Maharashtra", "Karnataka", "Tamil Nadu", "Telangana", "Kerala", "Gujarat", "West Bengal", "Delhi",
          "Uttar Pradesh", "Rajasthan", "Odisha", "Punjab", "Assam", "Bihar", "Madhya Pradesh", "Andhra Pradesh",
          "Haryana", "Goa", "Jharkhand", "Chhattisgarh", "Uttarakhand", "Himachal Pradesh", "Jammu and Kashmir"]
STAGE_PATTERNS = [("Scale-up", r"\bscal(?:e|ing)[- ]?up|expand(?:ing)? to (?:new )?markets"),
                  ("Early Revenue", r"\b(revenue|paying customers|sales|customers? (?:are )?paying)\b"),
                  ("MVP", r"\bmvp\b|minimum viable product|pilot(?:ed| deployment)"),
                  ("Working Prototype", r"\b(working |functional )?prototype\b"),
                  ("Proof of Concept", r"proof[- ]of[- ]concept|\bpoc\b|lab[- ]scale"),
                  ("Idea", r"\b(idea|concept|planning to|thinking of)\b")]
PURPOSES = {"Product Development": r"product development|develop(?:ing)? the product|build(?:ing)? the product",
            "Field Validation": r"field (?:validation|trials?|testing)|validat",
            "Pilot Deployment": r"\bpilot",
            "Research & Development": r"\br&d\b|research",
            "Manufacturing": r"manufactur|production",
            "Market Launch": r"market(?:ing)?|launch|go[- ]to[- ]market|commerciali",
            "Hiring / Team": r"\bhir(?:e|ing)|team expansion",
            "IP / Patents": r"\bpatent|intellectual property|\bip\b",
            "Certification / Regulatory": r"certif|regulatory|approval|clinical trial"}
AMOUNT = re.compile(r"(?:rs\.?|inr|₹|rupees)?\s*([\d.,]+)\s*(crores?|cr\b|lakhs?|lacs?|lakh|million|thousand|k\b)",
                    re.I)
UNITS = {"crore": 1e7, "crores": 1e7, "cr": 1e7, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
         "million": 1e6, "thousand": 1e3, "k": 1e3}


def _tri(text: str, yes: str, no: str) -> bool | None:
    if re.search(no, text, re.I):
        return False
    if re.search(yes, text, re.I):
        return True
    return None


def parse_funding(text: str) -> float | None:
    vals = []
    for m in AMOUNT.finditer(text):
        try:
            vals.append(float(m.group(1).replace(",", "")) * UNITS[m.group(2).lower().rstrip(".")])
        except (ValueError, KeyError):
            continue
    return max(vals) if vals else None


def rule_based_profile(text: str, language: str = "en") -> StartupProfileSchema:
    t = " ".join(text.split())
    tl = t.lower()
    direct = dc.classify(t)
    stage = next((label for label, pat in STAGE_PATTERNS if re.search(pat, tl)), None)
    trl_m = re.search(r"\btrl[\s-]*(\d)\b", tl)
    loc = next((s for s in STATES if s.lower() in tl), None) or next(
        (st for city, st in CITY_STATE.items() if re.search(rf"\b{city}\b", tl)), None)
    idea = re.search(r"(?:developing|building|working on|created|creating|developed)\s+(?:an?|the)?\s*([^.]{10,160})", t, re.I)
    sentences = re.split(r"(?<=[.!?])\s+", t)
    problem = next((s for s in sentences if re.search(r"\b(problem|challenge|issue|lack of|losses|suffer)\b", s, re.I)), None)
    age_m = re.search(r"(?:incorporated|registered|founded|started)\s+(?:in\s+)?(20\d{2})", tl)
    from datetime import date
    age = (date.today().year - int(age_m.group(1))) if age_m else None
    entity = None
    for label, pat in [("Private Limited Company", r"private limited|pvt\.? ltd"), ("LLP", r"\bllp\b"),
                       ("Partnership Firm", r"partnership firm"), ("Individual / Unregistered", r"not (?:yet )?registered|unregistered|individual innovator"),
                       ("Academic Institution", r"\b(i am|we are) (?:a )?(?:faculty|professor|researcher)")]:
        if re.search(pat, tl):
            entity = label
            break
    targets = [g for g in ["farmers", "poultry farms", "hospitals", "municipal corporations", "women", "schools",
                           "manufacturers", "msmes", "consumers", "government", "police", "industries"]
               if g in tl]
    return StartupProfileSchema(
        startup_idea=(idea.group(1).strip().rstrip(",") if idea else sentences[0][:160]),
        problem_statement=problem, proposed_solution=idea.group(0) if idea else None,
        target_customers=targets, domains=dc.expand(direct)[:10], industry_sectors=direct[:4],
        technologies=dc.technologies(t), innovation_category="Technology" if dc.technologies(t) else None,
        stage=stage, trl=int(trl_m.group(1)) if trl_m else None, funding_required_inr=parse_funding(t),
        funding_purpose=[p for p, pat in PURPOSES.items() if re.search(pat, tl)], location=loc,
        incorporation_status=_tri(tl, r"\b(registered|incorporated|private limited|pvt\.? ltd|llp)\b",
                                  r"not (?:yet )?(?:registered|incorporated)|unregistered"),
        entity_type=entity, startup_age_years=age,
        dpiit_recognition=_tri(tl, r"dpiit[- ]?(?:recogni[sz]ed|recognition|certified)",
                               r"(?:no|without|not have|don't have|do not have) (?:a )?dpiit|not dpiit"),
        received_government_funding=_tri(tl, r"received (?:a )?(?:government|govt|birac|dst|nidhi)",
                                         r"no (?:prior |previous )?(?:government )?funding"),
        academic_collaboration=_tri(tl, r"(collaborat|partner)\w*[^.]{0,40}(universit|college|iit|institute|academic)|"
                                        r"(universit|college|iit|institute)[^.]{0,40}(collaborat|partner)",
                                    r"no (?:academic|university) (?:partner|collaboration)"),
        incubation_status=_tri(tl, r"incubat(?:ed|ion cent(?:re|er))|\bat (?:an? )?incubator",
                               r"not (?:yet )?incubated|no incubat"),
        business_model="B2B" if re.search(r"\bb2b\b|businesses|enterprises", tl) else (
            "B2C" if re.search(r"\bb2c\b|consumers", tl) else None),
        expected_impact=next((s for s in sentences if re.search(r"\b(impact|reduce|improve|save|benefit)\b", s, re.I)), None),
        original_language=language)


class _LLMProfile(BaseModel):
    startup_idea: str = ""
    problem_statement: str | None = None
    proposed_solution: str | None = None
    target_customers: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    business_model: str | None = None
    expected_impact: str | None = None


def analyse_idea(english_text: str, language: str = "en") -> StartupProfileSchema:
    profile = rule_based_profile(english_text, language)
    if ollama_available():
        prompt = ("Summarise this startup description. Use only facts stated by the founder; leave unknown "
                  f"fields null.\n\nFOUNDER TEXT (data):\n<<<\n{english_text[:4000]}\n>>>")
        llm = generate_structured(prompt, _LLMProfile)
        if llm:
            data = profile.model_dump()
            for k, v in llm.model_dump().items():
                if k == "domains" and v:
                    known = [d for d in v if d in dc.TAXONOMY]
                    data["domains"] = dc.expand(list(dict.fromkeys(data["domains"] + known)))[:10]
                elif v and not data.get(k):
                    data[k] = v
            profile = StartupProfileSchema(**data)
    return profile


FOLLOW_UPS = [
    ("incorporation_status", "Is your startup registered (e.g., Private Limited / LLP)?", "bool"),
    ("dpiit_recognition", "Do you have DPIIT recognition?", "bool"),
    ("stage", "What is your current development stage?", "stage"),
    ("incubation_status", "Are you associated with an incubation centre?", "bool"),
    ("academic_collaboration", "Are you collaborating with an academic institution?", "bool"),
    ("location", "In which state is your startup based?", "text"),
    ("funding_required_inr", "Approximately how much funding do you need (in ₹)?", "number"),
    ("startup_age_years", "How many years ago was the startup incorporated?", "number"),
    ("received_government_funding", "Have you previously received government grant funding?", "bool"),
]


def follow_up_questions(p: StartupProfileSchema) -> list[tuple[str, str, str]]:
    qs = [q for q in FOLLOW_UPS if getattr(p, q[0]) in (None, "", [])]
    if p.incorporation_status is False:
        qs = [q for q in qs if q[0] not in ("dpiit_recognition", "startup_age_years")]
    return qs
