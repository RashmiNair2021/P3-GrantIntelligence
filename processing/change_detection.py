"""Detect meaningful changes between stored and freshly scraped versions."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from database.models import ChangeHistory
from database.schemas import FundingSchema

ELIGIBILITY_FIELDS = ("eligibility_criteria", "exclusion_criteria", "applicant_types", "startup_stage",
                      "dpiit_recognition_required", "incorporation_required", "maximum_startup_age_years",
                      "academic_partner_required", "incubator_required", "geographical_restrictions",
                      "trl_min", "trl_max")


@dataclass
class Change:
    change_type: str
    field: str | None
    old: str | None
    new: str | None
    message: str


def diff_schemes(old: FundingSchema, new: FundingSchema) -> list[Change]:
    out: list[Change] = []
    if old.closing_date != new.closing_date and new.closing_date:
        if old.closing_date and new.closing_date > old.closing_date:
            out.append(Change("deadline_extended", "closing_date", str(old.closing_date), str(new.closing_date),
                              "Application deadline extended."))
        else:
            out.append(Change("deadline_changed", "closing_date", str(old.closing_date), str(new.closing_date),
                              "Application deadline changed."))
    if new.application_status == "withdrawn" and old.application_status != "withdrawn":
        out.append(Change("withdrawn", "application_status", old.application_status, "withdrawn",
                          "Funding call withdrawn or cancelled."))
    if old.application_status in ("upcoming", "verification_required") and new.application_status in ("active", "rolling"):
        out.append(Change("newly_opened", "application_status", old.application_status, new.application_status,
                          "Applications are now open."))
    if (old.maximum_funding_inr, old.minimum_funding_inr) != (new.maximum_funding_inr, new.minimum_funding_inr):
        out.append(Change("funding_changed", "maximum_funding_inr", str(old.maximum_funding_inr),
                          str(new.maximum_funding_inr), "Funding amount updated."))
    for f in ELIGIBILITY_FIELDS:
        if getattr(old, f) != getattr(new, f):
            out.append(Change("eligibility_updated", f, str(getattr(old, f)), str(getattr(new, f)),
                              "Eligibility requirements updated."))
            break
    if old.application_url != new.application_url and new.application_url:
        out.append(Change("link_revised", "application_url", old.application_url, new.application_url,
                          "Application link revised."))
    old_refs = {r.url for r in old.source_references}
    for r in new.source_references:
        if r.url not in old_refs and r.document_title and "corrigend" in r.document_title.lower():
            out.append(Change("corrigendum", "source_references", None, r.url, "Corrigendum published."))
    return out


def record_changes(db: Session, opportunity_id: int, changes: list[Change]) -> None:
    for c in changes:
        db.add(ChangeHistory(opportunity_id=opportunity_id, change_type=c.change_type, field=c.field,
                             old_value=c.old, new_value=c.new, message=c.message))
