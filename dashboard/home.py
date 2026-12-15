"""PAGE 1 – Home: voice-first idea capture."""
from __future__ import annotations

import base64

import streamlit as st

from config.settings import get_settings
from dashboard import nav
from dashboard.common import demo_banner, language_options, mic_component, t
from database.database_manager import homepage_stats
from voice.language_detection import detect_language
from voice.speech_to_text import transcribe_bytes, whisper_available
from voice.translation import to_english
from intelligence.idea_analyser import analyse_idea

EXAMPLES = [
    "I am developing an artificial intelligence-based solution for detecting diseases in poultry farms using "
    "computer vision. We have developed a working prototype and require funding of approximately 20 lakh rupees "
    "for product development and field validation. We are based in Pune.",
    "हम कंप्यूटर विज़न से ठोस कचरे को अपने आप अलग करने वाली मशीन बना रहे हैं। हमारे पास प्रोटोटाइप है और हमें 30 लाख रुपये चाहिए।",
    "ഞങ്ങൾ UPI പേയ്‌മെന്റുള്ള സ്മാർട്ട് സാനിറ്ററി പാഡ് ഡിസ്പെൻസിങ് മെഷീൻ വികസിപ്പിക്കുന്നു. Working prototype ready, need 15 lakh.",
]


def _stats() -> None:
    s = homepage_stats()
    last = s["last_data_update"].strftime("%d %b %Y, %H:%M") if s["last_data_update"] else "No successful update yet"
    cols = st.columns(4)
    for c, (v, l) in zip(cols, [(s["verified_active_calls"], "Verified active calls"),
                                (s["funding_agencies"], "Funding agencies"),
                                (s["research_domains"], "Research domains"), (last, "Last update (UTC)")]):
        c.markdown(f"<div class='p3-stat'><div class='v' style='font-size:{'28px' if isinstance(v, int) else '15px'}'>"
                   f"{v}</div><div class='l'>{l}</div></div>", unsafe_allow_html=True)
    from database.database_manager import session_scope
    from database.models import ScraperLog
    from sqlalchemy import select
    with session_scope() as db:
        for code in ("DST", "ANRF", "DBT"):
            row = db.scalar(select(ScraperLog).where(ScraperLog.source_code == code)
                            .order_by(ScraperLog.id.desc()).limit(1))
            if row:
                st.caption(f"{code} · {row.status} · {row.calls_found} listings · {row.documents_processed} documents · {len(row.errors or [])} errors")
            else:
                st.caption(f"{code} · waiting for first collection")
    if st.button("Refresh collection status"):
        st.rerun()
    if s["total"] == 0:
        st.info("No listings yet. Allow several minutes for background collection or use Admin → Run Scraper "
                "before recommendations can be shown.")


def _process_audio(data: bytes, filename: str, lang: str, consent: bool, browser_text: str = "") -> None:
    if whisper_available():
        with st.spinner("Transcribing on the server…"):
            try:
                tr = transcribe_bytes(data, filename, None if lang == "auto" else lang, retain=consent)
                st.session_state.idea_text = tr.text or browser_text
                st.session_state.detected = (tr.language, tr.confidence)
                if tr.low_confidence:
                    st.warning("Recognition confidence is low. Please review and correct the transcription below.")
                return
            except Exception as e:
                st.warning(f"Server transcription failed ({e}).")
    if browser_text:
        st.session_state.idea_text = browser_text
    else:
        st.warning("Server speech recognition isn't installed on this deployment and your browser did not provide a "
                   "live transcript. Please use Chrome/Edge/Safari for live transcription, or type your idea.")


def render() -> None:
    demo_banner()
    st.markdown("""
<div class='p3-hero'>
  <span class='p3-badge'>P3 · GRANT INTELLIGENCE</span>
  <div class='p3-title'>Speak Your Idea.<br/>Discover Your Funding.</div>
  <p class="p3-sub">Tell us about your idea. We will find the right funding opportunities for you.</p>
</div>""", unsafe_allow_html=True)

    langs = {"auto": "Detect Language Automatically", **language_options()}
    c1, c2 = st.columns([2, 1])
    with c1:
        lang = st.selectbox("Select Language", list(langs), format_func=lambda k: langs[k],
                            index=list(langs).index(st.session_state.input_lang))
        st.session_state.input_lang = lang
    with c2:
        consent = st.checkbox("Keep my recording after processing", value=False,
                              help="Off by default. Recordings are deleted right after transcription.")

    st.caption("Browser transcription may send speech to your browser provider. For local-only transcription, upload an audio file to a local Whisper installation.")
    rec = mic_component(st.session_state.ui_lang if lang == "auto" else lang)
    if rec and rec.get("nonce") != st.session_state.get("last_nonce"):
        st.session_state.last_nonce = rec.get("nonce")
        audio = base64.b64decode(rec["audio_b64"]) if rec.get("audio_b64") else b""
        ext = ".mp4" if "mp4" in (rec.get("mime") or "") else ".webm"
        if audio:
            _process_audio(audio, f"recording{ext}", lang, consent, rec.get("transcript", ""))
        else:
            st.session_state.idea_text = rec.get("transcript", "")

    with st.expander("⬆️ Upload Audio"):
        up = st.file_uploader("Audio file (wav, mp3, m4a, ogg, webm, flac) – max "
                              f"{get_settings().max_upload_mb} MB", type=["wav", "mp3", "m4a", "ogg", "webm", "flac"])
        if up and st.button("Transcribe upload"):
            _process_audio(up.getvalue(), up.name, lang, consent)

    st.markdown("##### ✍️ Type Your Idea / Edit Transcription")
    with st.form("discovery"):
        idea = st.text_area("Your idea", value=st.session_state.idea_text, height=150,
                            label_visibility="collapsed",
                            placeholder="e.g. We are building an AI system that detects poultry diseases from camera images…")
        b1, b2 = st.columns(2)
        find = b1.form_submit_button(f"🔎 {t('find')}", type="primary", use_container_width=True)
        example = b2.form_submit_button("✨ Try an Example", use_container_width=True)
    if example:
        i = st.session_state.get("example_i", 0)
        st.session_state.idea_text = EXAMPLES[i % len(EXAMPLES)]
        st.session_state.example_i = i + 1
        st.rerun()
    if find:
        st.session_state.idea_text = idea
        text = st.session_state.idea_text.strip()
        if len(text) < 15:
            st.error("Please describe your idea in a sentence or two.")
        else:
            with st.spinner("Understanding your idea…"):
                det, conf, mixed = detect_language(text)
                src = det if lang == "auto" else lang
                english, backend = to_english(text, src)
                if src != "en" and backend == "unavailable":
                    st.session_state.translation_note = (
                        "Automatic translation isn't installed on this server, so your text was analysed using "
                        "keyword normalisation. Please review the extracted profile, or add a short English summary.")
                else:
                    st.session_state.translation_note = None
                st.session_state.ui_lang = src if src in language_options() else "en"
                st.session_state.english_text = english
                st.session_state.profile = analyse_idea(english, src).model_dump()
                st.session_state.detected = (src, conf, mixed)
                st.session_state.sections = None
            st.switch_page(nav.PAGES["profile"])

    if rec is None and not whisper_available():
        st.caption("🎙️ Live voice transcription uses your browser's speech service (Chrome, Edge, Safari, Android). "
                   "If unsupported, type your idea.")
    st.markdown("<br/>", unsafe_allow_html=True)
    _stats()
