"""Translation between Indian languages and English.

Backends (auto-selected):
* IndicTrans2 (AI4Bharat) via HuggingFace transformers – best quality for 22
  Indian languages; needs ~1–2 GB RAM per direction on CPU.
* Ollama (Qwen2.5) – reasonable for code-mixed text.
* Identity + glossary normalisation when no model is available (UI then
  translates key labels via the built-in UI dictionary, and the browser can
  still read results aloud in English).
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache

from config.settings import get_settings
from intelligence.llm_client import generate, ollama_available

log = logging.getLogger(__name__)
FLORES = {"en": "eng_Latn", "hi": "hin_Deva", "mr": "mar_Deva", "ml": "mal_Mlym", "ta": "tam_Taml",
          "te": "tel_Telu", "kn": "kan_Knda", "bn": "ben_Beng", "gu": "guj_Gujr", "pa": "pan_Guru",
          "or": "ory_Orya", "ur": "urd_Arab"}
# Common code-mixed / romanised words normalised to English before matching.
GLOSSARY = {"lakh rupaye": "lakh rupees", "lakh rupaye ki": "lakh rupees", "rupaye": "rupees", "paisa": "funding",
            "kheti": "agriculture", "kisan": "farmer", "murgi": "poultry", "murgipalan": "poultry farming",
            "bimari": "disease", "rog": "disease", "kachra": "waste", "dawakhana": "hospital",
            "shetkari": "farmer", "sheti": "agriculture", "kombdi": "poultry", "kozhi": "poultry",
            "krishi": "agriculture", "pashu": "livestock", "anudan": "grant", "nidhi": "fund",
            "लाख": "lakh", "करोड़": "crore", "कोटी": "crore", "ലക്ഷം": "lakh", "லட்சம்": "lakh"}
# Native-script concept lexicon (Hindi, Marathi, Malayalam, Tamil) used ONLY when no
# translation model is installed, so key concepts still reach the matcher.
GLOSSARY.update({
    # money / units
    "रुपये": "rupees", "रुपए": "rupees", "रुपयांची": "rupees", "रुपयांचा": "rupees", "രൂപ": "rupees", "ரூபாய்": "rupees",
    "लाखांचा": "lakh", "लाखांची": "lakh", "കോടി": "crore", "கோடி": "crore",
    "निधी": "funding", "फंडिंग": "funding", "अनुदान": "grant", "ധനസഹായം": "funding", "நிதி": "funding",
    "चाहिए": "need funding", "हवा आहे": "need funding", "आवश्यक": "required", "ആവശ്യമാണ്": "required", "தேவை": "required",
    # stage
    "प्रोटोटाइप": "working prototype", "प्रोटोटाईप": "working prototype", "പ്രോട്ടോടൈപ്പ്": "working prototype",
    "முன்மாதிரி": "working prototype", "प्रायोगिक": "pilot", "पायलट": "pilot",
    "पंजीकृत": "registered", "नोंदणीकृत": "registered", "രജിസ്റ്റർ": "registered", "பதிவு செய்யப்பட்ட": "registered",
    # technology
    "कृत्रिम बुद्धिमत्ता": "artificial intelligence", "कृत्रिम बुद्धिमत्तेवर": "artificial intelligence",
    "എഐ": "artificial intelligence", "செயற்கை நுண்ணறிவு": "artificial intelligence",
    "कंप्यूटर विज़न": "computer vision", "कंप्यूटर व्हिजन": "computer vision", "കമ്പ്യൂട്ടർ വിഷൻ": "computer vision",
    "கணினி பார்வை": "computer vision", "कैमरा": "camera", "कॅमेरा": "camera", "ക്യാമറ": "camera", "கேமரா": "camera",
    "ड्रोन": "drone", "ഡ്രോൺ": "drone", "ட்ரோன்": "drone", "रोबोट": "robot", "റോബോട്ട്": "robot", "ரோபோ": "robot",
    "बैटरी": "battery", "बॅटरी": "battery", "ബാറ്ററി": "battery", "பேட்டரி": "battery",
    "सौर": "solar", "സൗരോർജ്ജ": "solar", "சூரிய": "solar", "मशीन": "machine", "യന്ത്രം": "machine", "இயந்திரம்": "machine",
    # domains
    "मुर्गी": "poultry", "मुर्गियों": "poultry", "कुक्कुट": "poultry", "कोंबडी": "poultry", "कोंबड्यांच्या": "poultry",
    "കോഴി": "poultry", "കോഴിഫാം": "poultry farm", "கோழி": "poultry", "पोल्ट्री": "poultry", "പൗൾട്രി": "poultry",
    "रोग": "disease", "बीमारी": "disease", "बीमारियों": "disease", "आजार": "disease", "രോഗം": "disease",
    "രോഗങ്ങൾ": "disease", "நோய்": "disease", "नोय": "disease",
    "खेती": "agriculture", "कृषि": "agriculture", "शेती": "agriculture", "കൃഷി": "agriculture", "விவசாயம்": "agriculture",
    "किसान": "farmer", "शेतकरी": "farmer", "കർഷകർ": "farmers", "விவசாயிகள்": "farmers",
    "पशु": "livestock", "पशुधन": "livestock", "जनावरे": "livestock", "കന്നുകാലി": "livestock", "கால்நடை": "livestock",
    "कचरा": "waste", "कचरे": "waste", "ठोस कचरे": "solid waste", "घनकचरा": "solid waste", "മാലിന്യം": "waste",
    "கழிவு": "waste", "अलग करने": "segregation", "वर्गीकरण": "segregation", "വേർതിരിക്കൽ": "segregation", "பிரித்தல்": "segregation",
    "स्वास्थ्य": "health", "आरोग्य": "health", "ആരോഗ്യ": "health", "சுகாதார": "health",
    "अस्पताल": "hospital", "रुग्णालय": "hospital", "ആശുപത്രി": "hospital", "மருத்துவமனை": "hospital",
    "सेनेटरी पैड": "sanitary pad", "सॅनिटरी पॅड": "sanitary pad", "സാനിറ്ററി പാഡ്": "sanitary pad", "சானிட்டரி பேட்": "sanitary pad",
    "भीड़": "crowd", "गर्दी": "crowd", "ആൾക്കൂട്ടം": "crowd", "கூட்டம்": "crowd", "सुरक्षा": "public safety",
    "ऊर्जा": "energy", "അക്ഷയ ഊർജ്ജ": "renewable energy", "நவீகரிக்கத்தக்க": "renewable", "नवीकरणीय": "renewable",
    "जैव प्रौद्योगिकी": "biotechnology", "जैवतंत्रज्ञान": "biotechnology", "ബയോടെക്നോളജി": "biotechnology", "உயிரி தொழில்நுட்ப": "biotechnology",
    "स्वचालन": "automation", "ऑटोमेशन": "automation", "ഓട്ടോമേഷൻ": "automation", "தானியங்கி": "automation",
    "विश्वविद्यालय": "university", "विद्यापीठ": "university", "സർവകലാശാല": "university", "பல்கலைக்கழக": "university",
    "इनक्यूबेशन": "incubation centre", "इन्क्युबेशन": "incubation centre",
    "पुणे": "Pune", "मुंबई": "Mumbai", "कोच्चि": "Kochi", "കൊച്ചി": "Kochi", "ചെന്നൈ": "Chennai", "சென்னை": "Chennai",
    "महाराष्ट्र": "Maharashtra", "കേരളം": "Kerala", "கேரளா": "Kerala", "தமிழ்நாடு": "Tamil Nadu",
})


def normalise_code_mixed(text: str) -> str:
    out = text
    for k, v in sorted(GLOSSARY.items(), key=lambda x: -len(x[0])):
        out = re.sub(rf"(?<!\w){re.escape(k)}(?!\w)", v, out, flags=re.I)
    return out


@lru_cache(maxsize=4)
def _indictrans(direction: str):
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    name = {"indic-en": "ai4bharat/indictrans2-indic-en-dist-200M",
            "en-indic": "ai4bharat/indictrans2-en-indic-dist-200M"}[direction]
    tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(name, trust_remote_code=True)
    return tok, model


def _indictrans_translate(text: str, src: str, tgt: str) -> str | None:
    if get_settings().translation_backend not in ("auto", "indictrans2"):
        return None
    try:
        from IndicTransToolkit import IndicProcessor  # type: ignore
        direction = "indic-en" if tgt == "en" else "en-indic"
        tok, model = _indictrans(direction)
        ip = IndicProcessor(inference=True)
        sents = [s for s in re.split(r"(?<=[.!?।])\s+", text) if s.strip()]
        batch = ip.preprocess_batch(sents, src_lang=FLORES[src], tgt_lang=FLORES[tgt])
        enc = tok(batch, truncation=True, padding="longest", return_tensors="pt")
        gen = model.generate(**enc, max_length=256, num_beams=4)
        dec = tok.batch_decode(gen, skip_special_tokens=True)
        return " ".join(ip.postprocess_batch(dec, lang=FLORES[tgt]))
    except Exception as e:
        log.info("IndicTrans2 unavailable (%s)", e)
        return None


def _llm_translate(text: str, src: str, tgt: str) -> str | None:
    if not ollama_available():
        return None
    from voice.language_detection import SUPPORTED
    return generate(f"Translate the following {SUPPORTED.get(src, src)} text to {SUPPORTED.get(tgt, tgt)}. "
                    f"Keep numbers, amounts and scheme names unchanged. Output only the translation.\n\n{text}",
                    system="You are a precise translator.", temperature=0.0)


def translate(text: str, src: str, tgt: str) -> tuple[str, str]:
    """Return (translated text, backend used)."""
    if not text.strip() or src == tgt:
        return text, "identity"
    for fn, name in ((_indictrans_translate, "indictrans2"), (_llm_translate, "ollama")):
        out = fn(text, src, tgt)
        if out:
            return out.strip(), name
    return (normalise_code_mixed(text) if tgt == "en" else text), "unavailable"


def to_english(text: str, src: str) -> tuple[str, str]:
    if src == "en":
        return normalise_code_mixed(text), "glossary"
    return translate(text, src, "en")
