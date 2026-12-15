"""PAGE 7 – Multilingual AI funding assistant (RAG with citations)."""
from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

from dashboard.common import all_recs, current_profile, demo_banner, language_options, mic_component
from intelligence.explanation_engine import answer_question
from intelligence.hybrid_retriever import get_retriever
from voice.language_detection import detect_language
from voice.text_to_speech import browser_tts_html
from voice.translation import to_english, translate

SUGGESTIONS = ["Which funding opportunity should I prioritise?", "Do I need DPIIT recognition?",
               "Can I apply at the prototype stage?", "Which scheme provides the highest funding?",
               "What documents am I missing?", "Can I apply without registering a company?",
               "Can I collaborate with a university?", "What should I do next?"]


def _answer(q: str) -> None:
    lang, _, _ = detect_language(q)
    q_en = to_english(q, lang)[0]
    recs = all_recs()
    from processing.deadline_validator import section_for
    active = [r for r in recs if section_for(r.scheme) == "active" and r.eligibility.status != "RED"]
    if not active:
        st.info("No active matches without a known eligibility failure. Run a new search to refresh your profile.")
        return
    recs = active
    focus = [st.session_state.selected] if st.session_state.get("selected") and "this scheme" in q_en.lower() else None
    chunks = get_retriever().retrieve_chunks(q_en, focus or [r.opportunity_id for r in recs[:10]] or None)
    ans, cites = answer_question(q_en, chunks, current_profile(), active)
    if lang != "en":
        ans = translate(ans, "en", lang)[0]
    st.session_state.chat.append({"role": "user", "content": q})
    st.session_state.chat.append({"role": "assistant", "content": ans, "cites": cites, "lang": lang})


def render() -> None:
    demo_banner()
    st.markdown("## 💬 AI Funding Assistant")
    st.caption("Answers come from the official documents in the database, with citations. "
               "If the official information doesn't establish an answer, you'll be told that verification is required.")
    if not all_recs():
        st.info("Tip: run a funding search first so the assistant can answer about *your* matches.")
    with st.expander("🎙️ Ask by voice"):
        lang = st.selectbox("Language", list(language_options()), format_func=lambda k: language_options()[k], key="chat_lang")
        rec = mic_component(lang, key="chat_mic")
        if rec and rec.get("nonce") != st.session_state.get("chat_nonce") and rec.get("transcript"):
            st.session_state.chat_nonce = rec["nonce"]
            _answer(rec["transcript"])
    cols = st.columns(4)
    for i, s in enumerate(SUGGESTIONS):
        if cols[i % 4].button(s, key=f"sug{i}", use_container_width=True):
            _answer(s)
    for i, m in enumerate(st.session_state.chat):
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("cites"):
                with st.expander(f"Sources ({len(m['cites'])})"):
                    for c in m["cites"]:
                        st.markdown(f"[{c['n']}] [{c['title']}]({c['url']})" + (f" — page {c['page']}" if c['page'] else "")
                                    + f"  \n<span class='p3-note'>{c['text'][:220]}…</span>", unsafe_allow_html=True)
            if m["role"] == "assistant":
                components.html(browser_tts_html(m["content"], m.get("lang", "en")), height=46)
    q = st.chat_input("Ask about eligibility, documents, deadlines…")
    if q:
        _answer(q)
        st.rerun()
