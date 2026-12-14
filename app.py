"""P3 – AI-Powered Funding Discovery and Application Readiness Platform.

Run locally:  streamlit run app.py
"""
from __future__ import annotations

import logging

import streamlit as st

st.set_page_config(page_title="P3 – Speak Your Idea. Discover Your Funding.", page_icon="assets/logo.svg",
                   layout="wide", initial_sidebar_state="auto")

import os  # noqa: E402

# Streamlit Cloud: copy top-level P3_* secrets into the environment before settings load.
try:
    for _k, _v in st.secrets.items():
        if _k.startswith("P3_") and isinstance(_v, (str, int, float, bool)):
            os.environ.setdefault(_k, str(_v).lower() if isinstance(_v, bool) else str(_v))
except Exception:  # no secrets file locally
    pass

from config.settings import get_settings  # noqa: E402
from dashboard import (admin, chatbot, comparison, details, eligibility, home, nav, recommendations,  # noqa: E402
                       startup_profile, tracker)
from dashboard.common import init_state, inject_css, language_options  # noqa: E402
from database.database_manager import authenticate, create_user, init_db  # noqa: E402

logging.basicConfig(level=logging.INFO)


@st.cache_resource
def _boot() -> bool:
    init_db()
    s = get_settings()
    if s.demo_mode:
        from database.database_manager import list_opportunities
        if not list_opportunities(include_demo=True):
            from scripts.seed_demo_data import seed
            seed()
            from intelligence.hybrid_retriever import get_retriever
            get_retriever(rebuild=True)
    if s.is_production:
        from scheduler.scheduler import start_scheduler
        start_scheduler()
    return True


def _sidebar() -> None:
    with st.sidebar:
        st.image("assets/logo.svg", width=56)
        st.markdown("**P3 Grant Intelligence**")
        dark = st.toggle("Dark mode", value=st.session_state.theme == "dark")
        st.session_state.theme = "dark" if dark else "light"
        langs = language_options()
        st.session_state.ui_lang = st.selectbox("Display language", list(langs), format_func=lambda k: langs[k],
                                                index=list(langs).index(st.session_state.ui_lang))
        st.divider()
        u = st.session_state.user
        if u:
            st.caption(f"Signed in as {u['email']} ({u['role']})")
            if st.button("Sign out"):
                st.session_state.user = None
                st.rerun()
        else:
            with st.expander("Sign in / Register"):
                mode = st.radio("Account", ["Sign in", "Register"], horizontal=True, label_visibility="collapsed")
                email = st.text_input("Email", key="auth_email")
                pw = st.text_input("Password", type="password", key="auth_pw")
                if mode == "Register":
                    consent = st.checkbox("I consent to P3 storing my account and saved opportunities.")
                    if st.button("Create account"):
                        try:
                            if not consent:
                                raise ValueError("Consent is required to create an account.")
                            usr = create_user(email, pw, consent=True)
                            st.session_state.user = {"id": usr.id, "email": usr.email, "role": usr.role}
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
                elif st.button("Sign in"):
                    usr = authenticate(email, pw)
                    if usr:
                        st.session_state.user = {"id": usr.id, "email": usr.email, "role": usr.role}
                        st.rerun()
                    st.error("Invalid email or password.")
            st.caption("Guest access works without an account.")
        st.caption("Relevance scores show fit, not the probability of receiving funding. Always confirm with the "
                   "official guidelines.")


def main() -> None:
    _boot()
    init_state()
    inject_css()
    pages = {
        "home": st.Page(home.render, title="Home", icon="🎙️", url_path="home", default=True),
        "profile": st.Page(startup_profile.render, title="Your Idea", icon="🧠", url_path="idea"),
        "dashboard": st.Page(recommendations.render, title="Funding Dashboard", icon="📊", url_path="dashboard"),
        "details": st.Page(details.render, title="Opportunity Details", icon="📄", url_path="details"),
        "eligibility": st.Page(eligibility.render, title="Eligibility Analysis", icon="✅", url_path="eligibility"),
        "compare": st.Page(comparison.render, title="Compare", icon="⚖️", url_path="compare"),
        "assistant": st.Page(chatbot.render, title="AI Assistant", icon="💬", url_path="assistant"),
        "tracker": st.Page(tracker.render, title="My Tracker", icon="📌", url_path="tracker"),
        "admin": st.Page(admin.render, title="Admin", icon="🛠️", url_path="admin"),
    }
    nav.PAGES.clear()
    nav.PAGES.update(pages)
    _sidebar()
    st.navigation(list(pages.values()), position="sidebar").run()


main()
