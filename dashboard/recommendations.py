"""PAGE 3 – Personalised funding dashboard."""
from __future__ import annotations

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from config.settings import get_settings
from dashboard import nav
from dashboard.common import (all_recs, current_profile, demo_banner, opportunity_card_html, owner_key, saved_ids,
                              t, toggle_save)
from database.database_manager import get_opportunity, list_opportunities
from database.schemas import FundingSchema
from exports.calendar_generator import deadlines_ics
from exports.excel_generator import database_csv, matches_xlsx
from exports.pdf_generator import recommendation_report
from notifications.notification_manager import update_prefs
from voice.text_to_speech import browser_tts_html
from voice.translation import translate

SECTION_TITLES = {"active": "✅ Open calls · check eligibility", "upcoming": "🗓️ Upcoming Calls", "recurring": "🔁 Recurring Schemes",
                  "recently_closed": "⏹️ Recently Closed", "verification_required": "🔍 Requires Verification"}


def _coverage_note() -> str:
    """Tell users how much data the database holds, so empty results are understood."""
    from database.database_manager import homepage_stats
    s = homepage_stats()
    if s["total"] == 0:
        return ("⚠️ The funding database is empty – an administrator must run the scrapers (Admin → Run Scraper) "
                "before matches can appear.")
    opps = list_opportunities(approved_only=True)
    demo = sum(o.is_demo for o in opps)
    live = len(opps) - demo
    parts = [f"{live} live"] + ([f"{demo} demonstration"] if demo else [])
    note = (f"Searched {' + '.join(parts)} funding calls from {s['funding_agencies']} agencies "
            f"({s['verified_active_calls']} currently verified active).")
    if live == 0:
        note += " No live calls loaded yet – an administrator can run the scrapers from the Admin page."
    return note


def _filters(recs):
    with st.expander("🔧 Filters", expanded=False):
        c1, c2, c3 = st.columns(3)
        agencies = c1.multiselect("Funding agency", sorted({r.scheme.funding_agency for r in recs}))
        domains = c2.multiselect("Research domain", sorted({d for r in recs for d in r.scheme.research_domains}))
        statuses = c3.multiselect("Eligibility status", ["GREEN", "YELLOW", "ORANGE", "RED", "GREY"])
        c4, c5, c6 = st.columns(3)
        min_amt = c4.number_input("Minimum 'maximum funding' (₹)", 0, 10**10, 0, step=500000)
        stages = c5.multiselect("Startup stage", sorted({s for r in recs for s in r.scheme.startup_stage}))
        ftypes = c6.multiselect("Funding type", sorted({r.scheme.funding_type for r in recs}))
        c7, c8, c9 = st.columns(3)
        max_days = c7.number_input("Deadline within (days, 0 = any)", 0, 730, 0)
        states = c8.multiselect("State restriction", sorted({g for r in recs for g in r.scheme.geographical_restrictions}))
        collab = c9.selectbox("Collaboration requirement", ["Any", "Direct startup funding only",
                                                            "Requires academic collaboration", "Requires incubator"])

    def keep(r):
        s = r.scheme
        if agencies and s.funding_agency not in agencies: return False
        if domains and not set(domains) & set(s.research_domains): return False
        if statuses and r.eligibility.status not in statuses: return False
        if min_amt and (s.maximum_funding_inr or 0) < min_amt: return False
        if stages and not set(stages) & set(s.startup_stage): return False
        if ftypes and s.funding_type not in ftypes: return False
        if max_days and (r.days_remaining is None or not 0 <= r.days_remaining <= max_days): return False
        if states and not set(states) & set(s.geographical_restrictions): return False
        if collab == "Direct startup funding only" and r.eligibility.direct_startup_funding is False: return False
        if collab == "Requires academic collaboration" and not (r.eligibility.direct_startup_funding is False
                                                                 or s.academic_partner_required): return False
        if collab == "Requires incubator" and not s.incubator_required: return False
        return True
    return keep


def _actions(r, prefix: str) -> None:
    s, oid = r.scheme, r.opportunity_id
    cols = st.columns(6)
    if cols[0].button("View Details", key=f"{prefix}v{oid}", use_container_width=True):
        st.session_state.selected = oid
        st.switch_page(nav.PAGES["details"])
    if cols[1].button("Check Eligibility", key=f"{prefix}e{oid}", use_container_width=True):
        st.session_state.selected = oid
        st.switch_page(nav.PAGES["eligibility"])
    in_cmp = oid in st.session_state.compare
    if cols[2].button("✓ Comparing" if in_cmp else "Compare", key=f"{prefix}c{oid}", use_container_width=True):
        if in_cmp:
            st.session_state.compare.remove(oid)
        elif len(st.session_state.compare) < 5:
            st.session_state.compare.append(oid)
        else:
            st.toast("You can compare up to five opportunities.")
        st.rerun()
    saved = oid in saved_ids()
    if cols[3].button("★ Saved" if saved else "☆ Save", key=f"{prefix}s{oid}", use_container_width=True):
        toggle_save(oid)
        st.rerun()
    o = get_opportunity(oid)
    doc = next((d for d in (o.documents if o else []) if Path(d.local_path).exists()), None)
    if doc:
        cols[4].download_button("Guidelines", Path(doc.local_path).read_bytes(), file_name=f"{s.scheme_id}_guidelines.pdf",
                                mime="application/pdf", key=f"{prefix}d{oid}", use_container_width=True)
    else:
        cols[4].button("Guidelines", disabled=True, key=f"{prefix}d{oid}", use_container_width=True,
                       help="No official document stored for this call.")
    link = s.application_url or s.source_url
    if link:
        cols[5].link_button("Official portal ↗", link, use_container_width=True)


def render() -> None:
    demo_banner()
    p = current_profile()
    secs = st.session_state.get("sections")
    if not p or secs is None:
        st.info("Describe your idea on the Home page first.")
        if st.button("Go to Home"):
            st.switch_page(nav.PAGES["home"])
        return
    recs = all_recs()
    active = [r for r in secs["active"] if r.eligibility.status != "RED"]
    st.caption("Open means the listing deadline is current. Read the official notice to confirm applicant type and any restrictions.")
    st.markdown("## Your Personalised Funding Dashboard")
    st.caption(f"For: {p.startup_idea}")
    from database.database_manager import homepage_stats
    from datetime import datetime, timezone, timedelta
    current = homepage_stats()
    new_count = sum(o.first_seen.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc) - timedelta(days=7) for o in list_opportunities(approved_only=True))
    st.caption(f"{current['verified_active_calls']} open across agencies · {new_count} first seen in the past seven days")
    m = st.columns(5)
    m[0].metric("Open matches", len(active))
    m[1].metric("Meets verified criteria", sum(r.eligibility.status == "GREEN" for r in active))
    m[2].metric("Potentially eligible", sum(r.eligibility.status in ("YELLOW", "ORANGE") for r in active))
    m[3].metric("Closing soon (≤15 d)", sum(r.days_remaining is not None and 0 <= r.days_remaining <= 15 for r in active))
    m[4].metric("Saved", len(saved_ids()))

    lang = st.session_state.ui_lang
    summary = (f"We found {len(active)} open calls to review for your idea. " +
               (f"The top match is {active[0].scheme.scheme_name}, with eligibility status "
                f"{active[0].eligibility.label}." if active else t("no_match")))
    if lang != "en":
        summary = translate(summary, "en", lang)[0]
    components.html(browser_tts_html(summary, lang, "🔊 Listen to summary"), height=48)

    keep = _filters(recs)
    st.caption(_coverage_note())
    if not active:
        st.warning(t("no_match"))
        with st.form("notify"):
            email = st.text_input("Email for alerts (optional)")
            ok = st.checkbox("I consent to receive funding alerts. I can unsubscribe at any time.")
            if st.form_submit_button("Notify me") and ok:
                update_prefs(owner_key(), email=email or None, consent_notifications=True,
                             channels=["in_app"] + (["email"] if email else []))
                st.success("Alerts enabled.")

    tabs = st.tabs([f"{SECTION_TITLES[k]} ({len(secs[k])})" for k in SECTION_TITLES])
    for tab, key in zip(tabs, SECTION_TITLES):
        with tab:
            items = [r for r in secs[key] if keep(r)]
            if key != "active":
                st.caption({"upcoming": "Not yet open – prepare in advance.",
                            "recurring": "Rolling or recurring schemes.",
                            "recently_closed": "Closed in the last 60 days – watch for the next edition.",
                            "verification_required": "Deadline or current status could not be verified from official sources."}[key])
            if not items:
                st.write("No opportunities in this section.")
            for r in items:
                st.markdown(opportunity_card_html(r), unsafe_allow_html=True)
                _actions(r, key)

    weaker = secs.get("weaker") or []
    if weaker:
        with st.expander(f"🔅 Weaker matches ({len(weaker)}) – open calls outside your idea's main area",
                         expanded=not active):
            st.caption("These calls are open or upcoming but only loosely related to your idea (different sector or "
                       "only shared technology such as AI). They are not recommendations – check the scope carefully.")
            for r in weaker:
                st.markdown(opportunity_card_html(r), unsafe_allow_html=True)
                _actions(r, "weak")

    if st.session_state.compare:
        st.info(f"{len(st.session_state.compare)} selected for comparison.")
        if st.button("Open comparison →"):
            st.switch_page(nav.PAGES["compare"])

    st.markdown("### ⬇️ Export")
    demo = get_settings().demo_mode
    c = st.columns(4)
    import json
    st.download_button("Personalised matches, evidence and checklist (JSON)", json.dumps([r.model_dump(mode="json") for r in recs], ensure_ascii=False, indent=2), "P3.json", "application/json")
    c[0].download_button("Recommendation Report (PDF)", recommendation_report(p, active[:15] or recs[:15], demo),
                         "P3_Recommendation_Report.pdf", "application/pdf", use_container_width=True)
    c[1].download_button("Matching Opportunities (Excel)", matches_xlsx(p, recs, demo), "P3_Matches.xlsx",
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
    db = [(o.id, FundingSchema(**o.data), o.is_demo) for o in list_opportunities(approved_only=True)]
    c[2].download_button("Funding Database (CSV)", database_csv(db), "P3_Funding_Database.csv", "text/csv",
                         use_container_width=True)
    c[3].download_button("Deadline Calendar (ICS)", deadlines_ics([r.scheme for r in active + secs["upcoming"]]),
                         "P3_Deadlines.ics", "text/calendar", use_container_width=True)
