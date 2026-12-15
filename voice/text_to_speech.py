"""Text-to-speech.

Default: the browser's speechSynthesis (zero server cost, works on phones).
Optional server-side: gTTS (requires internet) for an MP3 download.
"""
from __future__ import annotations

import io
import json
import re

from voice.language_detection import BCP47


def speakable(text: str, max_chars: int = 1500) -> str:
    t = re.sub(r"[*_#`>|\[\]]", " ", text)
    t = re.sub(r"https?://\S+", "", t)
    return " ".join(t.split())[:max_chars]


def browser_tts_html(text: str, lang: str = "en", label: str = "🔊 Listen") -> str:
    """Return an HTML snippet with Play/Stop buttons using window.speechSynthesis."""
    payload = json.dumps(speakable(text)).replace("<", "\\u003c")
    tag = BCP47.get(lang, "en-IN")
    return f"""
<div style="display:flex;gap:8px;font-family:Inter,system-ui,sans-serif">
<button id="p" style="border:0;border-radius:999px;padding:8px 16px;background:#0f766e;color:#fff;cursor:pointer">{label}</button>
<button id="s" style="border:1px solid #cbd5e1;border-radius:999px;padding:8px 14px;background:#fff;cursor:pointer">Stop</button>
<span id="m" style="font-size:12px;color:#64748b;align-self:center"></span></div>
<script>
const t={payload}, lang="{tag}";
document.getElementById('p').onclick=()=>{{
  if(!('speechSynthesis' in window)){{document.getElementById('m').innerText='Text-to-speech not supported in this browser.';return;}}
  speechSynthesis.cancel(); const u=new SpeechSynthesisUtterance(t); u.lang=lang;
  const v=speechSynthesis.getVoices().find(v=>v.lang===lang)||speechSynthesis.getVoices().find(v=>v.lang.startsWith(lang.slice(0,2)));
  if(v)u.voice=v; else document.getElementById('m').innerText='No '+lang+' voice on this device; using default.';
  speechSynthesis.speak(u);}};
document.getElementById('s').onclick=()=>speechSynthesis.cancel();
</script>"""


def gtts_mp3(text: str, lang: str = "en") -> bytes | None:
    try:
        from gtts import gTTS
        buf = io.BytesIO()
        gTTS(speakable(text), lang=lang if lang != "or" else "en").write_to_fp(buf)
        return buf.getvalue()
    except Exception:
        return None
