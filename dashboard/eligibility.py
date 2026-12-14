"""PAGE 5 – Eligibility analysis with action plan."""
from __future__ import annotations

import streamlit as st

from config.settings import get_settings
from dashboard.common import all_recs, current_profile, demo_banner, status_badge
from exports.pdf_generator import eligibility_report, readiness_checklist
from intelligence.readiness_engine import action_plan, readiness

RESULT_ICON = {"match": "✅ Match", "mismatch": "⛔ Mismatch", "unknown": "❔ Unknown", "conditional": "🟠 Conditional",
               "not_applicable": "— N/A"}


def render() -> None:
    demo_banner()
    p, recs = current_profile(), all_recs()
    if not p or not recs:
        st.info("Run a funding search first.")
        return
    ids = [r.opportunity_id for r in recs]
    sel = st.session_state.get("selected")
    idx = ids.index(sel) if sel in ids else 0
    choice = st.selectbox("Funding opportunity", ids, index=idx, format_func=lambda i: next(
        r.scheme.scheme_name for r in recs if r.opportunity_id == i))
    st.session_state.selected = choice
    r = next(x for x in recs if x.opportunity_id == choice)
    st.markdown("## Eligibility Analysis")
    st.markdown(status_badge(r.eligibility.status, r.eligibility.label), unsafe_allow_html=True)
    st.write(r.eligibility.summary)
    if r.eligibility.direct_startup_funding is False:
        st.warning("This is an academic/research grant. It is **not** directly available to startups; it can only "
                   "be accessed through an eligible institution or principal investigator.")
    rows = [{"Requirement": c.criterion + ("" if c.mandatory else " (advisory)"),
             "Official requirement": c.official_requirement, "User profile": c.user_status,
             "Verification result": RESULT_ICON[c.result],
             "Action required": c.corrective_action or (f"Provide: {c.missing_information}" if c.missing_information else ""),
             "Source reference": (f"{c.source.url}" + (f" (p.{c.source.page})" if c.source and c.source.page else ""))
             if c.source else "Not available"} for c in r.eligibility.checks]
    st.dataframe(rows, use_container_width=True, hide_index=True,
                 column_config={"Source reference": st.column_config.LinkColumn("Source reference")})
    st.caption("Status is decided by deterministic rules only. Unknown information is never assumed.")

    score, missing, checklist = readiness(p, r.scheme, r.eligibility)
    st.markdown(f"### Application readiness: {score:.0f}%")
    st.progress(score / 100)
    for c in checklist:
        st.markdown(f"{'☑️' if c['done'] else '⬜'} {c['item']}  <span class='p3-note'>– {c['why']}</span>",
                    unsafe_allow_html=True)
    st.markdown("### Your personalised action plan")
    plan = action_plan(p, r.eligibility, r.scheme)
    for i, s in enumerate(plan, 1):
        st.markdown(f"{i}. {s}")
    demo = get_settings().demo_mode
    c = st.columns(2)
    c[0].download_button("Eligibility Analysis (PDF)", eligibility_report(p, r, plan, demo),
                         "P3_Eligibility_Analysis.pdf", "application/pdf", use_container_width=True)
    c[1].download_button("Application Readiness Checklist (PDF)", readiness_checklist(p, r, checklist, demo),
                         "P3_Readiness_Checklist.pdf", "application/pdf", use_container_width=True)
