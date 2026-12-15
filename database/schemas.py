"""Pydantic schemas shared by extraction, matching, API and UI.

Missing information is always represented by ``None`` (or an empty list) –
never by an invented default.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ApplicationStatus = Literal["active", "upcoming", "rolling", "closed", "withdrawn",
                            "verification_required"]
EligibilityStatus = Literal["GREEN", "YELLOW", "ORANGE", "RED", "GREY"]


class SourceReference(BaseModel):
    url: str
    document_title: str | None = None
    page: int | None = None
    excerpt: str | None = None


class FundingSchema(BaseModel):
    scheme_id: str = ""
    scheme_name: str = ""
    funding_agency: str = ""
    ministry: str = ""
    scheme_description: str = ""
    objectives: list[str] = Field(default_factory=list)
    research_domains: list[str] = Field(default_factory=list)
    industry_sectors: list[str] = Field(default_factory=list)
    technology_keywords: list[str] = Field(default_factory=list)
    applicant_types: list[str] = Field(default_factory=list)
    startup_stage: list[str] = Field(default_factory=list)
    trl_min: int | None = None
    trl_max: int | None = None
    minimum_funding_inr: float | None = None
    maximum_funding_inr: float | None = None
    funding_type: str = "Not specified"
    funding_duration: str = "Not specified"
    eligibility_criteria: list[str] = Field(default_factory=list)
    exclusion_criteria: list[str] = Field(default_factory=list)
    dpiit_recognition_required: bool | None = None
    incorporation_required: bool | None = None
    maximum_startup_age_years: float | None = None
    academic_partner_required: bool | None = None
    incubator_required: bool | None = None
    geographical_restrictions: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    opening_date: date | None = None
    closing_date: date | None = None
    closes_at: str | None = None
    date_conflict: bool = False
    deadline_timezone: str = "Asia/Kolkata"
    application_status: ApplicationStatus = "verification_required"
    application_url: str = ""
    official_pdf_url: str = ""
    source_url: str = ""
    source_references: list[SourceReference] = Field(default_factory=list)
    last_verified: str = ""
    extraction_confidence: float | None = None
    # P3 extensions
    is_rolling: bool = False
    is_research_grant_academic_only: bool | None = None
    previous_govt_funding_restriction: str | None = None
    application_procedure: list[str] = Field(default_factory=list)
    is_demo: bool = False

    @field_validator("trl_min", "trl_max")
    @classmethod
    def _trl_range(cls, v):
        if v is not None and not 1 <= v <= 9:
            return None
        return v

    @field_validator("minimum_funding_inr", "maximum_funding_inr")
    @classmethod
    def _positive(cls, v):
        if v is not None and v <= 0:
            return None
        return v

    @field_validator("extraction_confidence")
    @classmethod
    def _conf(cls, v):
        if v is None:
            return None
        return max(0.0, min(1.0, float(v)))


STAGES = ["Idea", "Proof of Concept", "Working Prototype", "MVP", "Early Revenue", "Growth", "Scale-up"]


class StartupProfileSchema(BaseModel):
    startup_idea: str = ""
    problem_statement: str | None = None
    proposed_solution: str | None = None
    target_customers: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    industry_sectors: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    innovation_category: str | None = None
    stage: str | None = None
    trl: int | None = None
    funding_required_inr: float | None = None
    funding_purpose: list[str] = Field(default_factory=list)
    location: str | None = None
    incorporation_status: bool | None = None
    entity_type: str | None = None  # Private Limited, LLP, Individual, Academic Institution...
    startup_age_years: float | None = None
    dpiit_recognition: bool | None = None
    existing_funding: str | None = None
    received_government_funding: bool | None = None
    academic_collaboration: bool | None = None
    incubation_status: bool | None = None
    business_model: str | None = None
    expected_impact: str | None = None
    available_documents: list[str] = Field(default_factory=list)
    original_language: str = "en"

    @field_validator("trl")
    @classmethod
    def _trl(cls, v):
        return v if v is None or 1 <= v <= 9 else None


class CriterionCheck(BaseModel):
    criterion: str
    official_requirement: str
    user_status: str
    result: Literal["match", "mismatch", "unknown", "conditional", "not_applicable"]
    mandatory: bool = True
    missing_information: str | None = None
    corrective_action: str | None = None
    source: SourceReference | None = None


class EligibilityReport(BaseModel):
    status: EligibilityStatus
    label: str
    checks: list[CriterionCheck]
    direct_startup_funding: bool | None
    summary: str


class Recommendation(BaseModel):
    opportunity_id: int
    scheme: FundingSchema
    relevance_score: float
    relevance_breakdown: dict[str, float]
    evidence_coverage: float
    eligibility: EligibilityReport
    readiness_score: float
    readiness_missing: list[str]
    information_confidence: float
    days_remaining: int | None
    why_matches: list[str]
    missing_requirements: list[str]
    section: Literal["active", "upcoming", "recurring", "recently_closed", "verification_required", "weaker"]
