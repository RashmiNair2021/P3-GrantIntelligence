"""Funding opportunity endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from database.database_manager import get_opportunity, homepage_stats, list_opportunities
from database.schemas import FundingSchema
from processing.deadline_validator import classify_status, days_remaining

router = APIRouter(prefix="/grants", tags=["grants"])


@router.get("/stats")
def stats():
    return homepage_stats()


@router.get("")
def grants(status: str | None = Query(None, description="active|upcoming|rolling|closed|verification_required"),
           agency: str | None = None, domain: str | None = None):
    out = []
    for o in list_opportunities(approved_only=True):
        s = FundingSchema(**o.data)
        st = classify_status(s)
        if status and st != status:
            continue
        if agency and agency.lower() not in s.funding_agency.lower():
            continue
        if domain and domain not in s.research_domains:
            continue
        out.append({"id": o.id, "scheme_name": s.scheme_name, "agency": s.funding_agency, "status": st,
                    "closing_date": s.closing_date, "days_remaining": days_remaining(s),
                    "maximum_funding_inr": s.maximum_funding_inr, "domains": s.research_domains,
                    "source_url": s.source_url, "last_verified": s.last_verified, "is_demo": o.is_demo})
    return out


@router.get("/{opp_id}")
def grant(opp_id: int):
    o = get_opportunity(opp_id)
    if not o:
        raise HTTPException(404, "Not found")
    s = FundingSchema(**o.data)
    return {"id": o.id, "status": classify_status(s), "scheme": s.model_dump(mode="json"), "is_demo": o.is_demo,
            "documents": [{"id": d.id, "title": d.title, "url": d.url, "pages": d.page_count, "sha256": d.sha256}
                          for d in o.documents]}


@router.get("/{opp_id}/documents/{doc_id}")
def download_document(opp_id: int, doc_id: int):
    o = get_opportunity(opp_id)
    d = next((d for d in (o.documents if o else []) if d.id == doc_id), None)
    if not d:
        raise HTTPException(404, "Document not found")
    return FileResponse(d.local_path, media_type="application/pdf", filename=f"{(d.title or 'guidelines')[:60]}.pdf")
