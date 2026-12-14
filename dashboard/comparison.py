"""PAGE 6 – Compare up to five funding opportunities."""
from __future__ import annotations

import streamlit as st

from config.settings import get_settings
from dashboard.common import all_recs, current_profile, demo_banner, money
from exports.pdf_generator import comparison_report
from intelligence.ranking_engine import sort_key


def best_reason(best, others) -> str:
    bits = [f"Prioritise **{best.scheme.scheme_name}**: eligibility {best.eligibility.label.lower()}",
            f"relevance {best.relevance_score:.0f}/100", f"readiness {best.readiness_score:.0f}%"]
    if best.days_remaining is not None and best.days_remaining >= 0:
        bits.append(f"{best.days_remaining} days to the deadline")
    if best.eligibility.direct_startup_funding is not False and any(o.eligibility.direct_startup_funding is False for o in others):
        bits.append("it funds startups directly (others need an academic route)")
    return ", ".join(bits) + "."


def render() -> None:
    demo_banner()
    p, recs = current_profile(), all_recs()
    if not recs:
        st.info("Run a funding search first.")
        return
    ids = [r.opportunity_id for r in recs]
    name = {r.opportunity_id: r.scheme.scheme_name for r in recs}
    chosen = st.multiselect("Choose up to five opportunities", ids, default=[i for i in st.session_state.compare if i in ids],
                            format_func=lambda i: name[i], max_selections=5)
    st.session_state.compare = chosen
    sel = [r for r in recs if r.opportunity_id in chosen]
    if len(sel) < 2:
        st.caption("Select at least two opportunities.")
        return
    sel.sort(key=sort_key)
    best = sel[0]
    attrs = {
        "Funding agency": lambda r: r.scheme.funding_agency,
        "Funding amount": lambda r: money(r.scheme.maximum_funding_inr),
        "Eligibility": lambda r: f"{r.eligibility.status} – {r.eligibility.label}",
        "Startup stage": lambda r: ", ".join(r.scheme.startup_stage) or "Not specified",
        "Deadline": lambda r: r.scheme.closing_date.strftime("%d %b %Y") if r.scheme.closing_date else
        ("Rolling" if r.scheme.is_rolling else "Verification required"),
        "Required documentation": lambda r: ", ".join(r.scheme.required_documents[:6]) or "Not specified",
        "Funding duration": lambda r: r.scheme.funding_duration,
        "Collaboration requirements": lambda r: "Academic institution must apply" if r.eligibility.direct_startup_funding is False
        else ("Academic partner" if r.scheme.academic_partner_required else ("Incubator" if r.scheme.incubator_required else "None stated")),
        "Application readiness": lambda r: f"{r.readiness_score:.0f}%",
        "Relevance score": lambda r: f"{r.relevance_score:.0f}/100",
    }
    table = {"Attribute": list(attrs)}
    for r in sel:
        col = ("⭐ " if r is best else "") + r.scheme.scheme_name[:60]
        table[col] = [f(r) for f in attrs.values()]
    st.dataframe(table, use_container_width=True, hide_index=True)
    reason = best_reason(best, sel[1:])
    st.success(reason)
    st.download_button("Funding Comparison Report (PDF)",
                       comparison_report(p, sel, reason.replace("**", ""), get_settings().demo_mode),
                       "P3_Funding_Comparison.pdf", "application/pdf")
