"""PAGE 8 – My funding tracker, notifications and preferences."""
from __future__ import annotations

import streamlit as st

from dashboard.common import demo_banner, money, owner_key
from database.database_manager import delete_user_data, session_scope
from database.models import ApplicationTracker, FundingOpportunity, SavedOpportunity
from database.schemas import FundingSchema
from exports.calendar_generator import deadlines_ics
from notifications.notification_manager import get_prefs, list_notifications, mark_read, update_prefs
from processing.deadline_validator import days_remaining

STAGES = ["Discovered", "Shortlisted", "Preparing Documents", "Ready to Apply", "Submitted", "Under Review",
          "Approved", "Rejected"]
DEFAULT_DOCS = ["Project proposal", "Pitch deck", "Budget", "Founder CVs", "Certificate of incorporation"]


def render() -> None:
    demo_banner()
    st.markdown("## 📌 My Funding Tracker")
    if not st.session_state.get("user"):
        st.caption("You are using guest access – your tracker lasts for this browser session. Sign in from the sidebar "
                   "to keep it.")
    t1, t2, t3 = st.tabs(["Applications", "Notifications", "Preferences & privacy"])
    with t1:
        with session_scope() as db:
            rows = db.query(ApplicationTracker, FundingOpportunity).join(
                FundingOpportunity, FundingOpportunity.id == ApplicationTracker.opportunity_id).filter(
                ApplicationTracker.owner_key == owner_key()).all()
            items = [(a.id, a.stage, dict(a.checklist or {}), a.notes, list(a.reminder_days or []), o.id,
                      FundingSchema(**o.data)) for a, o in rows]
        if not items:
            st.info("Save opportunities from the dashboard to track them here.")
        counts = {s: sum(i[1] == s for i in items) for s in STAGES}
        if items:
            st.bar_chart(counts, horizontal=True, height=220)
            st.download_button("Deadline calendar for tracked items (ICS)", deadlines_ics([i[6] for i in items]),
                               "P3_My_Deadlines.ics", "text/calendar")
        for tid, stage, checklist, notes, reminders, oid, s in items:
            dr = days_remaining(s)
            with st.expander(f"{s.scheme_name} · {stage}" + (f" · {dr} days left" if dr is not None and dr >= 0 else "")):
                st.caption(f"{s.funding_agency} · Max {money(s.maximum_funding_inr)}")
                new_stage = st.selectbox("Stage", STAGES, index=STAGES.index(stage), key=f"st{tid}")
                docs = s.required_documents or DEFAULT_DOCS
                st.markdown("**Document checklist**")
                new_check = {d: st.checkbox(d, value=checklist.get(d, False), key=f"ck{tid}{d}") for d in docs}
                new_notes = st.text_area("Notes", notes, key=f"nt{tid}")
                new_rem = st.multiselect("Remind me (days before deadline)", [30, 15, 7, 3, 1], default=reminders,
                                         key=f"rm{tid}")
                c = st.columns(2)
                if c[0].button("Save changes", key=f"sv{tid}"):
                    with session_scope() as db:
                        a = db.get(ApplicationTracker, tid)
                        a.stage, a.checklist, a.notes, a.reminder_days = new_stage, new_check, new_notes, new_rem
                    st.success("Saved.")
                if c[1].button("Remove", key=f"rmv{tid}"):
                    with session_scope() as db:
                        db.delete(db.get(ApplicationTracker, tid))
                        db.query(SavedOpportunity).filter_by(owner_key=owner_key(), opportunity_id=oid).delete()
                    st.rerun()
    with t2:
        notes = list_notifications(owner_key())
        if not notes:
            st.caption("No notifications yet.")
        for n in notes:
            st.markdown(f"{'🔵' if not n.read else '⚪'} **{n.title}** — {n.body}  \n"
                        f"<span class='p3-note'>{n.created_at:%d %b %Y %H:%M} · {', '.join(n.channels_sent)}</span>",
                        unsafe_allow_html=True)
        if notes and st.button("Mark all as read"):
            mark_read(owner_key())
            st.rerun()
    with t3:
        p = get_prefs(owner_key())
        with st.form("prefs"):
            consent = st.checkbox("I consent to receive funding alerts (you can unsubscribe at any time)",
                                  value=p.consent_notifications and not p.unsubscribed)
            email = st.text_input("Email", p.email or "")
            tg = st.text_input("Telegram chat ID (optional)", p.telegram_chat_id or "")
            channels = st.multiselect("Channels", ["in_app", "email", "telegram"], default=p.channels or ["in_app"])
            kinds = st.multiselect("Alert me about", ["new_match", "deadline_extended", "eligibility_changed",
                                                      "newly_opened", "closing_soon"], default=p.alert_kinds)
            if st.form_submit_button("Save preferences"):
                update_prefs(owner_key(), consent_notifications=consent, email=email or None,
                             telegram_chat_id=tg or None, channels=channels or ["in_app"], alert_kinds=kinds,
                             unsubscribed=not consent)
                st.success("Preferences saved.")
        st.markdown("**Your data**")
        st.caption("Your startup descriptions and recordings are never used for model training. Voice recordings are "
                   "deleted after transcription unless you opted to keep them.")
        if st.session_state.get("user") and st.button("🗑️ Delete my account and all my data", type="secondary"):
            delete_user_data(st.session_state.user["id"])
            st.session_state.clear()
            st.success("Your account and data were deleted.")
        if st.button("Clear this session's idea and results"):
            for k in ("profile", "sections", "idea_text", "english_text", "chat", "compare"):
                st.session_state.pop(k, None)
            st.rerun()
