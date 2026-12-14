"""Language detection for typed/transcribed text, incl. code-mixed input."""
from __future__ import annotations

import re

SUPPORTED = {"en": "English", "hi": "Hindi", "mr": "Marathi", "ml": "Malayalam", "ta": "Tamil", "te": "Telugu",
             "kn": "Kannada", "bn": "Bengali", "gu": "Gujarati", "pa": "Punjabi", "or": "Odia", "ur": "Urdu"}
# BCP-47 tags for browser speech recognition / synthesis
BCP47 = {"en": "en-IN", "hi": "hi-IN", "mr": "mr-IN", "ml": "ml-IN", "ta": "ta-IN", "te": "te-IN", "kn": "kn-IN",
         "bn": "bn-IN", "gu": "gu-IN", "pa": "pa-IN", "or": "or-IN", "ur": "ur-IN"}
SCRIPTS = [("ml", r"[ഀ-ൿ]"), ("ta", r"[஀-௿]"), ("te", r"[ఀ-౿]"),
           ("kn", r"[ಀ-೿]"), ("bn", r"[ঀ-৿]"), ("gu", r"[઀-૿]"),
           ("pa", r"[਀-੿]"), ("or", r"[଀-୿]"), ("ur", r"[؀-ۿ]"),
           ("deva", r"[ऀ-ॿ]")]
MARATHI_MARKERS = re.compile(r"(आहे|आहोत|आम्ही|करत|साठी|मध्ये|आणि|नाही|झाला|पाहिजे|लाख रुपये)")
HINDI_MARKERS = re.compile(r"(है|हैं|हम|के लिए|में|और|नहीं|चाहिए|रहे|कर रहे)")


def detect_language(text: str) -> tuple[str, float, bool]:
    """Return (iso code, confidence 0-1, is_code_mixed)."""
    if not text.strip():
        return "en", 0.0, False
    letters = [c for c in text if c.isalpha()]
    n = max(1, len(letters))
    counts = {code: len(re.findall(pat, text)) for code, pat in SCRIPTS}
    latin = sum(1 for c in letters if c.isascii())
    best, best_n = max(counts.items(), key=lambda x: x[1])
    if best_n == 0:
        try:
            from langdetect import detect_langs
            top = detect_langs(text)[0]
            return (top.lang if top.lang in SUPPORTED else "en"), float(top.prob), False
        except Exception:
            return "en", 0.6, False
    if best == "deva":
        m, h = len(MARATHI_MARKERS.findall(text)), len(HINDI_MARKERS.findall(text))
        best = "mr" if m > h else "hi"
    mixed = latin / n > 0.15 and best_n / n > 0.15
    return best, round(min(1.0, (best_n + 0.5 * latin * mixed) / n), 2), mixed
