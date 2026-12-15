"""PAGE 2 – Understanding your idea: editable profile + relevant follow-up questions."""
from __future__ import annotations

import streamlit as st

from dashboard import nav
from dashboard.common import current_profile, demo_banner, t
from database.schemas import STAGES, StartupProfileSchema
from intelligence.domain_classifier import TAXONOMY
from intelligence.idea_analyser import STATES, follow_up_questions
from intelligence.recommender import recommend
from voice.language_detection import SUPPORTED

TRI = {"Not sure / skip": None, "Yes": True, "No": False}
DOCS = ["Certificate Of Incorporation", "Dpiit Recognition Certificate", "Pitch Deck", "Detailed Project Report",
        "Budget", "Cv Of", "Pan", "Gst", "Audited Financial", "Incubator Letter", "Mou", "Patent"]


def _tri(label: str, value, key: str):
    opts = list(TRI)
    idx = opts.index(next(k for k, v in TRI.items() if v == value))
    return TRI[st.radio(label, opts, index=idx, horizontal=True, key=key)]


def render() -> None:
    demo_banner()
    p = current_profile()
    if not p:
        st.info("Start on the Home page by describing your idea.")
        if st.button("Go to Home"):
            st.switch_page(nav.PAGES["home"])
        return
    st.markdown(f"## {t('understood')}")
    det = st.session_state.get("detected")
    if det:
        st.caption(f"Detected language: {SUPPORTED.get(det[0], det[0])}" + (" · code-mixed" if len(det) > 2 and det[2] else ""))
    if st.session_state.get("translation_note"):
        st.warning(st.session_state.translation_note)
    with st.expander("English text used for matching"):
        st.write(st.session_state.english_text)

    qs = follow_up_questions(p)
    if qs:
        from voice.text_to_speech import browser_tts_html
        from voice.translation import translate
        import streamlit.components.v1 as components
        prompts = " ".join(q[1] for q in qs)
        lang = st.session_state.ui_lang
        if lang != "en":
            prompts = translate(prompts, "en", lang)[0]
        components.html(browser_tts_html(prompts, lang, "Listen to optional questions"), height=48)
        st.markdown("<div class='p3-card'><b>A few quick questions</b> (optional – skip any) improve eligibility checks."
                    "</div>", unsafe_allow_html=True)

    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        idea = c1.text_input("Startup idea", p.startup_idea)
        problem = c2.text_input("Problem statement", p.problem_statement or "")
        domains = st.multiselect("Research domains", sorted(TAXONOMY), default=[d for d in p.domains if d in TAXONOMY])
        c3, c4, c5 = st.columns(3)
        stage = c3.selectbox("Development stage", ["Not sure"] + STAGES,
                             index=(STAGES.index(p.stage) + 1) if p.stage in STAGES else 0)
        trl = c4.number_input("TRL (1–9, 0 = unknown)", 0, 9, p.trl or 0)
        funding = c5.number_input("Funding required (₹)", 0, 10**10, int(p.funding_required_inr or 0), step=100000)
        c6, c7 = st.columns(2)
        purposes = c6.multiselect("Purpose of funding", ["Product Development", "Field Validation", "Pilot Deployment",
                                                          "Research & Development", "Manufacturing", "Market Launch",
                                                          "Hiring / Team", "IP / Patents", "Certification / Regulatory"],
                                  default=p.funding_purpose)
        loc = c7.selectbox("State", ["Not specified"] + STATES,
                           index=(STATES.index(p.location) + 1) if p.location in STATES else 0)
        techs = st.text_input("Technologies (comma-separated)", ", ".join(p.technologies))
        st.markdown("**Status**")
        a, b = st.columns(2)
        with a:
            inc = _tri("Is your startup registered?", p.incorporation_status, "q_inc")
            dpiit = _tri("Do you have DPIIT recognition?", p.dpiit_recognition, "q_dpiit")
            incub = _tri("Associated with an incubation centre?", p.incubation_status, "q_incub")
        with b:
            acad = _tri("Collaborating with an academic institution?", p.academic_collaboration, "q_acad")
            prev = _tri("Received government grant funding before?", p.received_government_funding, "q_prev")
            age = st.number_input("Years since incorporation (0 = not applicable/unknown)", 0.0, 50.0,
                                  float(p.startup_age_years or 0), step=0.5)
        entity = st.selectbox("Entity type", ["Not specified", "Private Limited Company", "LLP", "Partnership Firm",
                                              "Individual / Unregistered", "Academic Institution"],
                              index=0 if not p.entity_type else ["Not specified", "Private Limited Company", "LLP",
                                                                 "Partnership Firm", "Individual / Unregistered",
                                                                 "Academic Institution"].index(p.entity_type))
        docs = st.multiselect("Documents you already have", DOCS, default=[d for d in p.available_documents if d in DOCS])
        go = st.form_submit_button("🎯 Find Matching Grants", type="primary", use_container_width=True)

    if go:
        newp = StartupProfileSchema(**{**p.model_dump(), "startup_idea": idea, "problem_statement": problem or None,
                                       "domains": domains, "stage": None if stage == "Not sure" else stage,
                                       "trl": trl or None, "funding_required_inr": funding or None,
                                       "funding_purpose": purposes, "location": None if loc == "Not specified" else loc,
                                       "technologies": [x.strip() for x in techs.split(",") if x.strip()],
                                       "incorporation_status": inc, "dpiit_recognition": dpiit,
                                       "incubation_status": incub, "academic_collaboration": acad,
                                       "received_government_funding": prev, "startup_age_years": age or None,
                                       "entity_type": None if entity == "Not specified" else entity,
                                       "available_documents": docs})
        st.session_state.profile = newp.model_dump()
        with st.spinner("Matching against the funding database…"):
            st.session_state.sections = recommend(newp, st.session_state.english_text)
        st.switch_page(nav.PAGES["dashboard"])
