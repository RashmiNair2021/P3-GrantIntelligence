"""Excel (matching opportunities) and CSV (funding database) exports."""
from __future__ import annotations

import csv
import io
from datetime import datetime
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from database.schemas import FundingSchema, Recommendation, StartupProfileSchema
from processing.deadline_validator import classify_status

FILL = {"GREEN": "DCFCE7", "YELLOW": "FEF9C3", "ORANGE": "FFEDD5", "RED": "FEE2E2", "GREY": "E2E8F0"}


def matches_xlsx(profile: StartupProfileSchema, recs: list[Recommendation], demo: bool = False) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Matching Opportunities"
    now = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y %H:%M IST")
    ws.append(["P3 – Matching Funding Opportunities"])
    ws.append([f"Generated {now}"] + (["DEMONSTRATION DATA – not real calls"] if demo else []))
    ws.append([f"Startup: {profile.startup_idea}"])
    ws.append([])
    headers = ["Scheme", "Agency", "Eligibility", "Relevance /100", "Readiness %", "Info confidence %",
               "Max funding (INR)", "Deadline (IST)", "Days left", "Domains", "Why it matches", "Missing requirements",
               "Application URL", "Official document", "Source URL", "Source pages", "Last verified"]
    ws.append(headers)
    hdr_row = ws.max_row
    for c in ws[hdr_row]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1F44")
    for r in recs:
        s = r.scheme
        ws.append([s.scheme_name, s.funding_agency, f"{r.eligibility.status} – {r.eligibility.label}",
                   r.relevance_score, r.readiness_score, r.information_confidence, s.maximum_funding_inr,
                   s.closing_date.isoformat() if s.closing_date else ("Rolling" if s.is_rolling else "Not verified"),
                   r.days_remaining, ", ".join(s.research_domains[:6]), " | ".join(r.why_matches),
                   " | ".join(r.missing_requirements), s.application_url, s.official_pdf_url, s.source_url,
                   ", ".join(sorted({str(x.page) for x in s.source_references if x.page})), s.last_verified])
        ws.cell(ws.max_row, 3).fill = PatternFill("solid", fgColor=FILL[r.eligibility.status])
        ws.cell(ws.max_row, 7).number_format = "#,##0"
    widths = [48, 30, 34, 12, 12, 14, 16, 14, 10, 36, 60, 60, 40, 40, 40, 12, 22]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=hdr_row + 1):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = ws.cell(hdr_row + 1, 2)
    ws.auto_filter.ref = f"A{hdr_row}:{get_column_letter(len(headers))}{ws.max_row}"
    el = wb.create_sheet("Eligibility Findings")
    el.append(["Scheme", "Criterion", "Official requirement", "Your status", "Result", "Mandatory",
               "Corrective action", "Source", "Page"])
    for c in el[1]:
        c.font = Font(bold=True)
    for r in recs:
        for c in r.eligibility.checks:
            el.append([r.scheme.scheme_name, c.criterion, c.official_requirement, c.user_status, c.result,
                       "Yes" if c.mandatory else "No", c.corrective_action or c.missing_information or "",
                       c.source.url if c.source else "", c.source.page if c.source else None])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def database_csv(schemes: list[tuple[int, FundingSchema, bool]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "scheme_name", "agency", "ministry", "status", "opening_date", "closing_date", "rolling",
                "min_funding_inr", "max_funding_inr", "funding_type", "domains", "applicant_types",
                "dpiit_required", "incorporation_required", "max_startup_age_years", "academic_partner_required",
                "incubator_required", "academic_only", "application_url", "official_pdf_url", "source_url",
                "last_verified", "extraction_confidence", "is_demo"])
    for oid, s, demo in schemes:
        w.writerow([oid, s.scheme_name, s.funding_agency, s.ministry, classify_status(s), s.opening_date,
                    s.closing_date, s.is_rolling, s.minimum_funding_inr, s.maximum_funding_inr, s.funding_type,
                    "; ".join(s.research_domains), "; ".join(s.applicant_types), s.dpiit_recognition_required,
                    s.incorporation_required, s.maximum_startup_age_years, s.academic_partner_required,
                    s.incubator_required, s.is_research_grant_academic_only, s.application_url, s.official_pdf_url,
                    s.source_url, s.last_verified, s.extraction_confidence, demo])
    return buf.getvalue().encode("utf-8-sig")
