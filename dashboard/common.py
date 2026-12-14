"""Shared UI helpers: theme, i18n, state, cards, mic component."""
from __future__ import annotations

import html
import uuid
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from config.settings import BASE_DIR, get_settings
from database.database_manager import session_scope
from database.models import ApplicationTracker, SavedOpportunity
from database.schemas import Recommendation, StartupProfileSchema
from voice.language_detection import BCP47, SUPPORTED

_mic = components.declare_component("p3_mic", path=str(BASE_DIR / "dashboard" / "components" / "mic"))

# Key UI strings. Languages without an entry fall back to English; results text is
# translated by voice.translation when a translation backend is installed.
I18N = {
    "tell": {"en": "Tell us about your startup idea.", "hi": "हमें अपने स्टार्टअप आइडिया के बारे में बताइए।",
             "mr": "तुमच्या स्टार्टअप कल्पनेबद्दल आम्हाला सांगा.", "ml": "നിങ്ങളുടെ സ്റ്റാർട്ടപ്പ് ആശയത്തെക്കുറിച്ച് പറയൂ.",
             "ta": "உங்கள் ஸ்டார்ட்அப் யோசனையைப் பற்றி சொல்லுங்கள்.", "te": "మీ స్టార్టప్ ఆలోచన గురించి చెప్పండి.",
             "kn": "ನಿಮ್ಮ ಸ್ಟಾರ್ಟ್‌ಅಪ್ ಕಲ್ಪನೆಯ ಬಗ್ಗೆ ತಿಳಿಸಿ.", "bn": "আপনার স্টার্টআপ আইডিয়ার কথা বলুন।",
             "gu": "તમારા સ્ટાર્ટઅપ વિચાર વિશે અમને જણાવો.", "pa": "ਸਾਨੂੰ ਆਪਣੇ ਸਟਾਰਟਅੱਪ ਵਿਚਾਰ ਬਾਰੇ ਦੱਸੋ।",
             "or": "ଆପଣଙ୍କ ଷ୍ଟାର୍ଟଅପ୍ ଧାରଣା ବିଷୟରେ କୁହନ୍ତୁ।", "ur": "ہمیں اپنے اسٹارٹ اپ آئیڈیا کے بارے میں بتائیں۔"},
    "find": {"en": "Find My Funding", "hi": "मेरी फंडिंग खोजें", "mr": "माझा निधी शोधा", "ml": "എന്റെ ഫണ്ടിംഗ് കണ്ടെത്തുക",
             "ta": "என் நிதியைக் கண்டறி", "te": "నా నిధులు కనుగొను", "kn": "ನನ್ನ ಹಣಕಾಸು ಹುಡುಕಿ", "bn": "আমার তহবিল খুঁজুন",
             "gu": "મારું ભંડોળ શોધો", "pa": "ਮੇਰੀ ਫੰਡਿੰਗ ਲੱਭੋ", "or": "ମୋ ପାଣ୍ଠି ଖୋଜନ୍ତୁ", "ur": "میری فنڈنگ تلاش کریں"},
    "understood": {"en": "Here is what we understood about your idea.", "hi": "आपके आइडिया के बारे में हमने यह समझा।",
                   "mr": "तुमच्या कल्पनेबद्दल आम्हाला हे समजले.", "ml": "നിങ്ങളുടെ ആശയത്തെക്കുറിച്ച് ഞങ്ങൾ മനസ്സിലാക്കിയത് ഇതാ.",
                   "ta": "உங்கள் யோசனையைப் பற்றி நாங்கள் புரிந்துகொண்டது இதோ."},
    "no_match": {"en": "No verified active funding opportunities currently match your idea. We can notify you when a suitable opportunity opens.",
                 "hi": "फिलहाल आपके आइडिया से मेल खाने वाला कोई सत्यापित सक्रिय फंडिंग अवसर नहीं है। उपयुक्त अवसर खुलने पर हम आपको सूचित कर सकते हैं।",
                 "mr": "सध्या तुमच्या कल्पनेशी जुळणारी कोणतीही सत्यापित सक्रिय निधी संधी नाही. योग्य संधी उघडल्यावर आम्ही तुम्हाला कळवू शकतो.",
                 "ml": "നിലവിൽ നിങ്ങളുടെ ആശയത്തിന് യോജിക്കുന്ന സ്ഥിരീകരിച്ച സജീവ ഫണ്ടിംഗ് അവസരങ്ങളില്ല. അനുയോജ്യമായ അവസരം തുറക്കുമ്പോൾ ഞങ്ങൾ അറിയിക്കാം.",
                 "ta": "தற்போது உங்கள் யோசனைக்கு பொருந்தும் சரிபார்க்கப்பட்ட செயலில் உள்ள நிதி வாய்ப்புகள் இல்லை. பொருத்தமான வாய்ப்பு திறக்கும்போது அறிவிக்கிறோம்."},
}
STATUS_ICON = {"GREEN": "✅", "YELLOW": "🟡", "ORANGE": "🟠", "RED": "⛔", "GREY": "⚪"}


def t(key: str) -> str:
    lang = st.session_state.get("ui_lang", "en")
    return I18N.get(key, {}).get(lang) or I18N.get(key, {}).get("en", key)


def init_state() -> None:
    ss = st.session_state
    ss.setdefault("session_id", uuid.uuid4().hex)
    ss.setdefault("user", None)  # {"id", "email", "role"}
    ss.setdefault("ui_lang", "en")
    ss.setdefault("input_lang", "auto")
    ss.setdefault("theme", "light")
    ss.setdefault("idea_text", "")
    ss.setdefault("profile", None)
    ss.setdefault("english_text", "")
    ss.setdefault("sections", None)
    ss.setdefault("compare", [])
    ss.setdefault("selected", None)
    ss.setdefault("chat", [])


def owner_key() -> str:
    u = st.session_state.get("user")
    return f"user:{u['id']}" if u else f"guest:{st.session_state['session_id']}"


def inject_css() -> None:
    css = Path(BASE_DIR / "assets" / "styles.css").read_text()
    dark = st.session_state.get("theme") == "dark"
    extra = ""
    if dark:
        extra = (".stApp{background:#0b1220!important;color:#e2e8f0} .stApp p, .stApp label, .stApp li, .stApp span, "
                 ".stApp h1, .stApp h2, .stApp h3, .stApp h4 {color:#e2e8f0} "
                 "section[data-testid='stSidebar']{background:#0e1628} ")
    st.markdown(f"<style>{css}{extra}</style>", unsafe_allow_html=True)
    st.markdown(f"<script>document.querySelector('.stApp')?.classList.toggle('p3-dark',{str(dark).lower()})</script>",
                unsafe_allow_html=True)
    if dark:
        st.markdown("<style>.p3-card,.p3-stat{background:#111a2e;border-color:#1f2a44} .p3-card h3{color:#e2e8f0}"
                    ".p3-stat .v{color:#14b8a6} .p3-meta,.p3-note{color:#94a3b8} .p3-chip{background:#16213a;color:#e2e8f0;"
                    "border-color:#1f2a44} .p3-title{background:linear-gradient(90deg,#e2e8f0,#14b8a6);"
                    "-webkit-background-clip:text;background-clip:text}"
                    ".stApp button[kind='secondary'], .stApp .stDownloadButton button, .stApp .stLinkButton a"
                    "{background:#16213a!important;color:#e2e8f0!important;border-color:#2a3a5e!important}"
                    ".stApp [data-baseweb='select']>div, .stApp input, .stApp textarea, .stApp [data-baseweb='input']"
                    "{background:#111a2e!important;color:#e2e8f0!important;border-color:#2a3a5e!important}"
                    ".stApp div[data-testid='stExpander'] details{background:#111a2e;border-color:#1f2a44}"
                    ".stApp [data-testid='stChatInput'] textarea{background:#111a2e!important}</style>",
                    unsafe_allow_html=True)


def demo_banner() -> None:
    if get_settings().demo_mode:
        st.markdown("<div class='p3-demo'>⚠️ DEMONSTRATION DATA – the funding calls shown are fictional and exist only "
                    "to demonstrate the platform. They are not real government schemes.</div>", unsafe_allow_html=True)


def mic_component(lang: str, key: str = "mic"):
    return _mic(prompt=t("tell"), lang_tag=BCP47.get(lang, "en-IN"), dark=st.session_state.get("theme") == "dark",
                live_transcription=True, key=key, default=None)


def esc(x) -> str:
    return html.escape(str(x)) if x is not None else ""


def money(v) -> str:
    if not v:
        return "Not specified"
    if v >= 1e7:
        return f"₹{v / 1e7:.2f} Cr"
    if v >= 1e5:
        return f"₹{v / 1e5:.1f} lakh"
    return f"₹{v:,.0f}"


def status_badge(status: str, label: str) -> str:
    return f"<span class='p3-status p3-{status}'>{STATUS_ICON[status]} {esc(label)}</span>"


def meter(v: float) -> str:
    return f"<div class='p3-meter'><span style='width:{max(0, min(100, v)):.0f}%'></span></div>"


def opportunity_card_html(r: Recommendation) -> str:
    s = r.scheme
    dl = s.closing_date.strftime("%d %b %Y") if s.closing_date else ("Rolling" if s.is_rolling else "Verification required")
    days = "" if r.days_remaining is None else (f"{r.days_remaining} days left" if r.days_remaining >= 0 else "Closed")
    why = "".join(f"<li>{esc(w)}</li>" for w in r.why_matches[:3])
    miss = "".join(f"<li>{esc(m)}</li>" for m in r.missing_requirements[:3]) or "<li>None detected</li>"
    direct = ("<span class='p3-chip'>🎓 Academic route – not direct startup funding</span>"
              if r.eligibility.direct_startup_funding is False else "")
    return f"""
<div class='p3-card'>
  <div style='display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap'>
    <div><h3>{esc(s.scheme_name)}</h3><div class='p3-meta'>{esc(s.funding_agency)}</div></div>
    <div>{status_badge(r.eligibility.status, r.eligibility.label)}</div>
  </div>
  <div class='p3-kv'>
    <div>Maximum funding<b>{money(s.maximum_funding_inr)}</b></div>
    <div>Deadline (IST)<b>{dl}</b>{esc(days)}</div>
    <div>Relevance<b>{r.relevance_score:.0f}/100</b>{meter(r.relevance_score)}</div>
    <div>Readiness<b>{r.readiness_score:.0f}%</b>{meter(r.readiness_score)}</div>
    <div>Info confidence<b>{r.information_confidence:.0f}%</b>{meter(r.information_confidence)}</div>
  </div>
  <div class='p3-row'>{''.join(f"<span class='p3-chip'>{esc(d)}</span>" for d in s.research_domains[:5])}{direct}</div>
  <div class='p3-meta'>{esc(s.scheme_description[:260])}{'…' if len(s.scheme_description) > 260 else ''}</div>
  <div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;margin-top:8px'>
    <div><b style='font-size:13px'>Why this matches</b><ul class='p3-meta'>{why}</ul></div>
    <div><b style='font-size:13px'>Missing requirements</b><ul class='p3-meta'>{miss}</ul></div>
  </div>
  <div class='p3-note'>Last verified: {esc(s.last_verified[:10] if s.last_verified else 'not recorded')} ·
  Evidence coverage {r.evidence_coverage * 100:.0f}% · Relevance is not the probability of receiving funding.</div>
</div>"""


def is_saved(opp_id: int) -> bool:
    with session_scope() as db:
        return db.query(SavedOpportunity).filter_by(owner_key=owner_key(), opportunity_id=opp_id).first() is not None


def toggle_save(opp_id: int) -> bool:
    with session_scope() as db:
        row = db.query(SavedOpportunity).filter_by(owner_key=owner_key(), opportunity_id=opp_id).first()
        if row:
            db.delete(row)
            return False
        db.add(SavedOpportunity(owner_key=owner_key(), opportunity_id=opp_id))
        if not db.query(ApplicationTracker).filter_by(owner_key=owner_key(), opportunity_id=opp_id).first():
            db.add(ApplicationTracker(owner_key=owner_key(), opportunity_id=opp_id, stage="Discovered"))
        return True


def saved_ids() -> list[int]:
    with session_scope() as db:
        return [r.opportunity_id for r in db.query(SavedOpportunity).filter_by(owner_key=owner_key())]


def current_profile() -> StartupProfileSchema | None:
    p = st.session_state.get("profile")
    return StartupProfileSchema(**p) if isinstance(p, dict) else p


def all_recs() -> list[Recommendation]:
    secs = st.session_state.get("sections") or {}
    return [r for k, v in secs.items() if k != "weaker" for r in v]


def find_rec(opp_id: int) -> Recommendation | None:
    return next((r for r in all_recs() if r.opportunity_id == opp_id), None)


def language_options() -> dict[str, str]:
    return SUPPORTED
