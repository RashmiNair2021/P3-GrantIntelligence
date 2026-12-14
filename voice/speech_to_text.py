"""Server-side multilingual speech recognition.

Order of preference:
1. Faster-Whisper (local, CPU int8 by default) – auto language detection,
   handles code-mixed Hindi-English / Marathi-English / Malayalam-English.
2. AI4Bharat IndicConformer via NeMo (optional, if installed) for Indic languages
   when Whisper confidence is low.
3. Browser Web Speech API (client-side fallback in the UI) – no server work.

Audio files are deleted after processing unless the user consents to retention.
"""
from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass

from config.settings import get_settings

log = logging.getLogger(__name__)
ALLOWED_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".webm", ".flac", ".mp4"}
_whisper = None


@dataclass
class Transcript:
    text: str
    language: str
    confidence: float
    engine: str
    low_confidence: bool


def whisper_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def _load_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        s = get_settings()
        _whisper = WhisperModel(s.whisper_model, device=s.whisper_device, compute_type=s.whisper_compute_type)
    return _whisper


def _indic_asr(path: str, lang: str) -> str | None:
    """Optional AI4Bharat IndicConformer (requires nemo_toolkit + model weights)."""
    try:
        import nemo.collections.asr as nemo_asr  # type: ignore
        model = nemo_asr.models.ASRModel.from_pretrained("ai4bharat/indicconformer_stt_multi_hybrid_rnnt_large")
        model.cur_decoder = "ctc"
        return model.transcribe([path], batch_size=1, language_id=lang)[0]
    except Exception as e:
        log.info("IndicConformer unavailable: %s", e)
        return None


def validate_upload(filename: str, size_bytes: int) -> None:
    ext = os.path.splitext(filename.lower())[1]
    if ext not in ALLOWED_EXT:
        raise ValueError(f"Unsupported audio format {ext}. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    if size_bytes > get_settings().max_upload_mb * 1024 * 1024:
        raise ValueError(f"File exceeds {get_settings().max_upload_mb} MB limit.")


def transcribe_bytes(data: bytes, filename: str = "audio.wav", language: str | None = None,
                     retain: bool = False) -> Transcript:
    validate_upload(filename, len(data))
    if not whisper_available():
        raise RuntimeError("Server speech recognition is not installed on this deployment. "
                           "Use the browser microphone (live transcription) or type your idea.")
    suffix = os.path.splitext(filename)[1] or ".wav"
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        model = _load_whisper()
        segments, info = model.transcribe(path, language=language if language and language != "auto" else None,
                                          beam_size=5, vad_filter=True)
        segs = list(segments)
        text = " ".join(s.text.strip() for s in segs).strip()
        import math
        conf = float(sum(math.exp(s.avg_logprob) for s in segs) / len(segs)) if segs else 0.0
        lang = info.language
        engine = f"faster-whisper:{get_settings().whisper_model}"
        if conf < 0.45 and lang in ("hi", "mr", "ml", "ta", "te", "kn", "bn", "gu", "pa", "or"):
            alt = _indic_asr(path, lang)
            if alt:
                text, engine, conf = alt, "ai4bharat-indicconformer", max(conf, 0.5)
        return Transcript(text=text, language=lang, confidence=round(conf, 2), engine=engine,
                          low_confidence=conf < 0.5 or not text)
    finally:
        if not (retain or get_settings().retain_audio):
            try:
                os.remove(path)
            except OSError:
                pass
