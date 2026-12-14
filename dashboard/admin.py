"""PAGE 9 – Administrator dashboard (role-based access)."""
from __future__ import annotations

import plotly.express as px
import streamlit as st
from sqlalchemy import select

from database.database_manager import admin_stats, audit, session_scope
from database.models import ChangeHistory, FundingDocument, FundingOpportunity, ScraperLog
from database.schemas import FundingSchema
from extractors.llm_extractor import extract_funding
from extractors.pdf_extractor import extract_pdf
from scheduler.scheduler import load_schedule, next_runs, save_schedule
from scrapers.scraper_manager import add_custom_source, all_sources, run_all


def _require_admin() -> bool:
    u = st.session_state.get("user")
    if not u or u.get("role") != "admin":
        st.error("Administrator access required. Sign in with an administrator account from the sidebar.")
        return False
    return True


def _reprocess() -> int:
    n = 0
    with session_scope() as db:
        for d in db.scalars(select(FundingDocument)):
            try:
                ex = extract_pdf(d.local_path)
            except Exception:
                d.ocr_failed = True
                continue
            d.pages, d.tables, d.page_count, d.is_scanned, d.ocr_failed = ex.pages, ex.tables, ex.page_count, ex.is_scanned, ex.ocr_failed
            o = d.opportunity
            if o:
                old = FundingSchema(**o.data)
                new = extract_funding(old.scheme_name, ex.full_text, ex.pages, old.funding_agency, old.ministry,
                                      old.source_url, d.url, old.application_url, d.title)
                new.is_demo = old.is_demo
                from database.database_manager import save_opportunity
                save_opportunity(db, new, o.agency, o.call_year, is_demo=o.is_demo)
            n += 1
    return n


def render() -> None:
    st.markdown("## 🛠️ Admin Dashboard")
    if not _require_admin():
        return
    actor = f"user:{st.session_state.user['id']}"
    s = admin_stats()
    cols = st.columns(4)
    for i, (k, label) in enumerate([("total_schemes", "Total schemes"), ("active_calls", "Active calls"),
                                    ("expired_calls", "Expired calls"), ("new_calls_7d", "New calls (7 d)"),
                                    ("modified_calls_7d", "Modified calls (7 d)"), ("duplicates_removed", "Duplicates removed"),
                                    ("documents_processed", "Documents processed"), ("ocr_failures", "OCR failures"),
                                    ("avg_confidence", "Avg extraction confidence"), ("manual_review", "Needs manual review")]):
        cols[i % 4].metric(label, s[k] if s[k] is not None else "–")
    st.caption("Statistics cover live (non-demonstration) data only.")
    st.caption(f"Last successful scrape: {s['last_success'] or 'never'} · Next scheduled runs: {next_runs() or 'scheduler not running in this process'}")

    tabs = st.tabs(["Scrapers", "Review records", "Change history", "Logs", "Sources & schedule"])
    with tabs[0]:
        srcs = all_sources()
        codes = st.multiselect("Sources", [x["code"] for x in srcs], default=[x["code"] for x in srcs if x.get("enabled")])
        c = st.columns(3)
        if c[0].button("▶️ Run Scraper", type="primary"):
            audit(actor, "run_scraper", ",".join(codes))
            with st.spinner("Scraping official portals politely (robots.txt, rate limits)…"):
                res = run_all(codes)
            for r in res:
                (st.success if r["status"] == "success" else st.warning)(
                    f"{r['source']}: {r['status']} · found {r['calls_found']} · new {r['new']} · modified {r['modified']} "
                    f"· docs {r['documents_processed']} · errors {len(r['errors'])}")
                for e in r["errors"][:5]:
                    st.caption(e)
        if c[1].button("🔄 Refresh All Sources"):
            audit(actor, "refresh_all")
            with st.spinner("Refreshing all enabled sources…"):
                res = run_all(None)
            st.write(res)
        if c[2].button("📄 Reprocess Documents"):
            audit(actor, "reprocess_documents")
            with st.spinner("Re-extracting stored documents…"):
                st.success(f"Reprocessed {_reprocess()} documents.")
    with tabs[1]:
        with session_scope() as db:
            pend = [(o.id, o.scheme_name, o.funding_agency, o.extraction_confidence, o.review_status, o.data, o.is_demo)
                    for o in db.scalars(select(FundingOpportunity).order_by(FundingOpportunity.review_status.desc(),
                                                                            FundingOpportunity.extraction_confidence))]
        flt = st.radio("Show", ["pending", "approved", "rejected", "all"], horizontal=True)
        for oid, name, ag, conf, rs, data, demo in pend:
            if flt != "all" and rs != flt:
                continue
            with st.expander(f"{'[demo] ' if demo else ''}{name} · {ag} · conf {conf or 0:.2f} · {rs}"):
                sch = FundingSchema(**data)
                st.json({k: v for k, v in sch.model_dump(mode="json").items() if k not in ("source_references",)},
                        expanded=False)
                c = st.columns(2)
                if c[0].button("Approve", key=f"ap{oid}"):
                    with session_scope() as db:
                        db.get(FundingOpportunity, oid).review_status = "approved"
                    audit(actor, "approve_record", str(oid))
                    st.rerun()
                if c[1].button("Reject", key=f"rj{oid}"):
                    with session_scope() as db:
                        db.get(FundingOpportunity, oid).review_status = "rejected"
                    audit(actor, "reject_record", str(oid))
                    st.rerun()
    with tabs[2]:
        with session_scope() as db:
            ch = [{"When": c.detected_at, "Opportunity": c.opportunity_id, "Type": c.change_type, "Message": c.message,
                   "Old": c.old_value, "New": c.new_value}
                  for c in db.scalars(select(ChangeHistory).order_by(ChangeHistory.detected_at.desc()).limit(300))]
        st.dataframe(ch, use_container_width=True, hide_index=True)
    with tabs[3]:
        with session_scope() as db:
            logs = [{"Source": l.source_code, "Started": l.started_at, "Finished": l.finished_at, "Status": l.status,
                     "Pages": l.pages_fetched, "Calls": l.calls_found, "New": l.new_calls, "Modified": l.modified_calls,
                     "Docs": l.documents_processed, "OCR fail": l.ocr_failures, "Errors": " | ".join(l.errors or [])[:500]}
                    for l in db.scalars(select(ScraperLog).order_by(ScraperLog.started_at.desc()).limit(200))]
        if logs:
            fig = px.bar(logs, x="Started", y="Calls", color="Source", title="Calls found per run", height=300)
            st.plotly_chart(fig, use_container_width=True)
        st.dataframe(logs, use_container_width=True, hide_index=True)
    with tabs[4]:
        st.dataframe([{k: v for k, v in x.items() if k != "scraper"} for x in all_sources()], use_container_width=True)
        with st.form("addsrc"):
            st.markdown("**Add Funding Portal**")
            code = st.text_input("Code (e.g. BIRAC)")
            name = st.text_input("Name")
            home = st.text_input("Home URL (https://…)")
            listing = st.text_area("Listing URLs (one per line)")
            if st.form_submit_button("Add portal") and code and home.startswith("https://"):
                add_custom_source(code, name or code, home, [u.strip() for u in listing.splitlines() if u.strip()])
                audit(actor, "add_portal", code)
                st.success(f"Added {code}.")
        sch = load_schedule()
        with st.form("sched"):
            st.markdown("**Scraping schedule (IST)**")
            hours = st.text_input("Hours (cron, e.g. 6,18)", sch["scrape_hours"])
            minute = st.number_input("Minute", 0, 59, int(sch["scrape_minute"]))
            rh = st.number_input("Reminder hour", 0, 23, int(sch["reminder_hour"]))
            if st.form_submit_button("Save schedule"):
                try:
                    save_schedule(hours, int(minute), int(rh))
                    audit(actor, "update_schedule", hours)
                    st.success("Schedule updated.")
                except ValueError as e:
                    st.error(f"Invalid schedule: {e}")
