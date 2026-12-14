"""Speech recognition endpoint (server-side Faster-Whisper)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from api.security import rate_limited
from voice.speech_to_text import transcribe_bytes, whisper_available

router = APIRouter(prefix="/voice", tags=["voice"], dependencies=[Depends(rate_limited)])


@router.get("/status")
def status():
    return {"server_asr": whisper_available(), "browser_fallback": True}


@router.post("/transcribe")
async def transcribe(audio: UploadFile = File(...), language: str = Form("auto"),
                     retain_consent: bool = Form(False)):
    data = await audio.read()
    try:
        t = transcribe_bytes(data, audio.filename or "audio.webm", language, retain=retain_consent)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return t.__dict__
