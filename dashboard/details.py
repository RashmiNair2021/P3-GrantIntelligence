"""PAGE 4 – Funding opportunity details."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from dashboard import nav
from dashboard.common import current_profile, demo_banner, esc, find_rec, money, status_badge
from database.database_manager import get_opportunity
from database.schemas import FundingSchema
from intelligence.explanation_engine import explain
from processing.deadline_validator import classify_status


def _list(title: str, items: list[str]) -> None:
    st.markdown(f"**{title}**")
    if items:
        for i in items:
            st.markdown(f"- {i}")
    else:
        st.caption("Not specified in the extracted official text.")


def render() -> None:
    demo_banner()
    oid = st.session_state.get("selected")
    o = get_opportunity(oid) if oid else None
    if not o:
        st.info("Select an opportunity from the dashboard.")
        return
    s = FundingSchema(**o.data)
    rec = find_rec(oid)
    if st.button("← Back to dashboard"):
        st.switch_page(nav.PAGES["dashboard"])
    st.markdown(f"## {esc(s.scheme_name)}")
    st.caption(f"{s.funding_agency} · {s.ministry} · Status: {classify_status(s).replace('_', ' ')}")
    if rec:
        st.markdown(status_badge(rec.eligibility.status, rec.eligibility.label), unsafe_allow_html=True)

    tabs = st.tabs(["Overview", "Eligibility", "Dates & Documents", "Sources"])
    with tabs[0]:
        st.markdown("**Scheme overview**")
        st.write(s.scheme_description or "Not specified.")
        _list("Funding objectives", s.objectives)
        c = st.columns(3)
        c[0].metric("Maximum funding", money(s.maximum_funding_inr))
        c[1].metric("Funding type", s.funding_type)
        c[2].metric("Duration", s.funding_duration)
        if rec:
            st.markdown("### Why P3 Recommended This Opportunity")
            p = current_profile()
            with st.spinner("Preparing explanation…"):
                st.write(explain(p, s, rec.eligibility, rec.why_matches))
            st.caption("Explanation is based on rule-engine results. The relevance score is not the probability of funding.")
    with tabs[1]:
        _list("Eligible applicants", s.applicant_types)
        _list("Eligibility criteria", s.eligibility_criteria)
        _list("Exclusion criteria", s.exclusion_criteria)
        flags = {"DPIIT recognition required": s.dpiit_recognition_required, "Incorporation required": s.incorporation_required,
                 "Academic partner required": s.academic_partner_required, "Incubator required": s.incubator_required,
                 "Academic-only research grant": s.is_research_grant_academic_only}
        st.table({"Condition": list(flags), "Official position": ["Not specified" if v is None else ("Yes" if v else "No")
                                                                   for v in flags.values()]})
        if st.button("Open full eligibility analysis"):
            st.switch_page(nav.PAGES["eligibility"])
    with tabs[2]:
        c = st.columns(2)
        c[0].metric("Opening date", s.opening_date.strftime("%d %b %Y") if s.opening_date else "Not specified")
        c[1].metric("Closing date (IST)", s.closing_date.strftime("%d %b %Y") if s.closing_date else
                    ("Rolling" if s.is_rolling else "Verification required"))
        _list("Required documents", s.required_documents)
        _list("Application procedure", s.application_procedure)
    with tabs[3]:
        st.markdown("**Official source references**")
        for r in s.source_references:
            st.markdown(f"- [{esc(r.document_title or 'Source')}]({r.url})" + (f" — page {r.page}" if r.page else "")
                        + (f"  \n  _“{esc(r.excerpt[:200])}”_" if r.excerpt else ""))
        st.markdown(f"Source page: {s.source_url}")
        st.caption(f"Last verified: {s.last_verified or 'not recorded'} · Extraction confidence: "
                   f"{(s.extraction_confidence or 0) * 100:.0f}%")
        for d in o.documents:
            if Path(d.local_path).exists():
                st.download_button(f"⬇️ Original PDF: {d.title or 'document'} ({d.page_count or '?'} pages)",
                                   Path(d.local_path).read_bytes(), f"{s.scheme_id}_{d.id}.pdf", "application/pdf",
                                   key=f"doc{d.id}")
    if s.application_url or s.source_url:
        st.link_button("Apply on Official Website ↗", s.application_url or s.source_url, type="primary")
