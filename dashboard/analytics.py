"""Aggregate agency data only. No founder information appears here."""
from collections import Counter
import pandas as pd
import plotly.express as px
import streamlit as st
from database.database_manager import list_opportunities
from database.schemas import FundingSchema
from processing.deadline_validator import classify_status


def render():
    st.title("Funding landscape")
    rows = list_opportunities(approved_only=True)
    if not rows:
        st.info("No listings yet. Check collection status on Home.")
        return
    calls = [FundingSchema(**r.data) for r in rows]
    active = [s for s in calls if classify_status(s) in ("active", "rolling")]
    st.caption("All collected calls except rejected entries. Multiple domains can apply to one call.")
    cols = st.columns(2)
    groups = [
        ("Calls by agency", [s.funding_agency for s in calls]),
        ("Application status", [classify_status(s).replace("_", " ").title() for s in calls]),
        ("Research domains", [d for s in calls for d in s.research_domains]),
        ("Upcoming deadlines", sorted(str(s.closing_date) for s in active if s.closing_date)),
        ("Month first discovered", sorted(r.first_seen.strftime("%Y-%m") for r in rows)),
        ("Reported ceilings · ₹ lakh", [str(round(s.maximum_funding_inr/100000, 2)) for s in calls if s.maximum_funding_inr])]
    for i, (title, values) in enumerate(groups):
        with cols[i % 2]:
            st.subheader(title)
            if not values:
                st.caption("No reported values.")
                continue
            data = pd.DataFrame(Counter(values).items(), columns=["Group", "Calls"])
            fig = px.bar(data, y="Group", x="Calls", orientation="h", text="Calls",
                         color_discrete_sequence=["#087e78" if i % 2 == 0 else "#17395d"])
            fig.update_yaxes(type="category", title=None, autorange="reversed")
            fig.update_layout(height=max(225, 36*len(data)+80), margin=dict(t=10,b=10))
            st.plotly_chart(fig, key=f"chart{i}", use_container_width=True)
    st.dataframe([{"Call":s.scheme_name, "Status":classify_status(s), "Source":s.source_url,
                   "Checked":s.last_verified} for s in calls],
                 column_config={"Source":st.column_config.LinkColumn(display_text="Official notice")},hide_index=True)
